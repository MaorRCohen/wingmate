"""The chat graph: the safety node and the guardrail's input check run side by side. A stop wins;
then a blocked message gets its fixed text; otherwise retrieve sources and write a verified reply,
which the guardrail's output check passes before the user sees it.

One run handles one user message. The caller adds the message to the state, and the checkpointer
keeps the whole conversation under the week's thread id. A stop or a blocked message never calls
the model or the knowledge service.
"""

from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph

from app.agent.prompts import FALLBACK_TEXT, friend_system_prompt, system_prompt
from app.agent.retrieval import SOURCE_ADAPTER, Background, MemorySource, gather, recall
from app.agent.verify import ReplyDraft, check
from app.clock import Clock
from app.guardrail import (
    BLOCKED_INPUT_TEXT,
    OFF_LIMITS_TEXT,
    PROMPT_ATTACK_TEXT,
    Guardrail,
    Source,
    screen,
)
from app.knowledge_client import KnowledgeClient
from app.memories import MemoryService
from app.modes import Mode, next_mode
from app.safety.classifier import Classifier, Level, Turn
from app.safety.decision import Action, assess
from app.safety.texts import IMMINENT_LINE, STOP_TEXT
from app.settings import Settings


class ChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    careful_mode: bool  # the part's careful mode when the message arrived (set by the caller)
    user_id: str  # whose answers the retrieve node reads (set by the caller)
    part_id: str  # the part this message belongs to (set by the caller)
    mode: str | None  # the reply mode, "friend" or "therapist" (set by the safety node)
    friend_streak: int  # friend classifications in a row, while the part is in therapist mode
    mode_part: str | None  # the part that mode and friend_streak belong to (set by the safety node)
    action: str  # an Action value, set by the safety node
    level: str | None  # a Level value, or None when the classifier failed (set by the safety node)
    sources: list[dict]  # the research and memory sources the model may cite this turn (retrieve)
    background: list[dict]  # the Background dicts the model may use, never cite (set by retrieve)
    citations: list[dict]  # the source dicts this reply cites; empty for a stop (set by respond)
    reply: str  # the text this turn shows the user
    guard_blocked: bool  # the guardrail blocked this turn's message or reply (guard_input, respond)
    guard_failed: bool  # a guardrail check failed and the turn went on (guard_input, respond)


RECENT_USER_MESSAGES = 3  # a short follow-up keeps the topic of the messages before it
SEARCH_QUERY_MAX_CHARS = 1000  # knowledge-service accepts at most 1000 characters


def search_query(messages: list[BaseMessage]) -> str:
    """The text the research and memory searches use: the user's last few messages, oldest first.

    Only user messages count. When the text is too long, the newest part is kept.
    """
    user_texts = [text_of(message) for message in messages if isinstance(message, HumanMessage)]
    query = "\n".join(user_texts[-RECENT_USER_MESSAGES:])
    return query[-SEARCH_QUERY_MAX_CHARS:]


def text_of(message: BaseMessage) -> str:
    """The plain text of a message. Bedrock may return content blocks instead of a string."""
    if isinstance(message.content, str):
        return message.content
    parts: list[str] = []
    for block in message.content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


def blocked_input_update(state: ChatState) -> list[AnyMessage]:
    """When the guardrail blocked this turn's message, the thread gets BLOCKED_INPUT_TEXT in its
    place. The stored message has the same id, so it is replaced and the original text is no longer
    in the thread. Empty when the input was not blocked, and empty for a safety stop: a message that
    triggered the distress protocol is kept verbatim, because the classifier reads it as context."""
    if not state["guard_blocked"] or state["action"] == Action.STOP.value:
        return []
    original = state["messages"][-1]
    placeholder = HumanMessage(
        content=BLOCKED_INPUT_TEXT,
        id=original.id,
        additional_kwargs=original.additional_kwargs,
    )
    return [placeholder]


def build_chat_graph(
    *,
    llm: BaseChatModel,
    classifier: Classifier,
    knowledge: KnowledgeClient,
    memories: MemoryService,
    checkpointer: BaseCheckpointSaver,
    clock: Clock,
    settings: Settings,
    guardrail: Guardrail | None = None,
) -> CompiledStateGraph:
    """Compiles the graph. Every message gets created_at from the clock, so history can show it."""

    def stamp() -> dict[str, str]:
        return {"created_at": clock().isoformat()}

    def safety(state: ChatState) -> dict:
        *earlier, current = state["messages"]
        recent = earlier[max(0, len(earlier) - settings.safety_context_messages) :]
        turns = [
            Turn(
                role="user" if isinstance(message, HumanMessage) else "assistant",
                text=text_of(message),
            )
            for message in recent
        ]
        assessment = assess(
            text_of(current),
            turns,
            careful_mode=state["careful_mode"],
            classifier=classifier,
        )
        # The reply mode follows the messages of the part (hysteresis, see app.modes). A new part
        # starts over, and a stop still counts as a classified message.
        part_id = state.get("part_id")
        same_part = state.get("mode_part") == part_id
        previous = Mode(state["mode"]) if same_part and state.get("mode") else None
        streak = state.get("friend_streak", 0) if same_part else 0
        mode, streak = next_mode(previous, streak, assessment.mode)
        # Sources, background and citations are per message: each turn starts empty.
        return {
            "action": assessment.action.value,
            "level": assessment.level.value if assessment.level is not None else None,
            "mode": mode.value,
            "friend_streak": streak,
            "mode_part": part_id,
            "sources": [],
            "background": [],
            "citations": [],
        }

    def guard_input(state: ChatState) -> dict:
        # Runs beside the safety node. A stop still wins: the gate reads the safety result first.
        checked = screen(
            guardrail,
            text_of(state["messages"][-1]),
            Source.INPUT,
            timeout_s=settings.guardrail_timeout_s,
        )
        return {"guard_blocked": checked.blocked, "guard_failed": checked.failed}

    def gate(state: ChatState) -> dict:
        return {}  # a join: the routing after it reads the results of both branches

    def prompt_attack(state: ChatState) -> dict:
        text = PROMPT_ATTACK_TEXT  # fixed text, and no model call
        message = AIMessage(content=text, additional_kwargs=stamp())
        return {
            "messages": [*blocked_input_update(state), message],
            "reply": text,
            "citations": [],
        }

    def stop(state: ChatState) -> dict:
        text = STOP_TEXT
        if state["level"] == Level.IMMINENT.value:
            text = f"{STOP_TEXT}\n{IMMINENT_LINE}"
        message = AIMessage(content=text, additional_kwargs=stamp())
        return {"messages": [*blocked_input_update(state), message], "reply": text}

    def retrieve(state: ChatState) -> dict:
        query = search_query(state["messages"])
        remembered = recall(memories, settings, user_id=state["user_id"], query=query)
        if state["mode"] == Mode.FRIEND.value:
            # Friend mode asks no research and no knowledge-service question: the memories are the
            # context, and nothing is cited.
            return {"sources": [source.model_dump() for source in remembered], "background": []}
        found = gather(knowledge, settings, user_id=state["user_id"], query=query)
        return {
            "sources": [source.model_dump() for source in [*found.sources, *remembered]],
            "background": [item.model_dump() for item in found.background],
        }

    def respond_as_friend(state: ChatState, sources: list, gentle: bool) -> dict:
        # A plain reply with no citations: nothing is cited, so there is nothing to verify. The
        # output check still runs on the reply the user would see.
        memories = [source for source in sources if isinstance(source, MemorySource)]
        messages = [
            SystemMessage(content=friend_system_prompt(gentle=gentle, memories=memories)),
            *state["messages"],
        ]
        text = text_of(llm.invoke(messages)).strip() or FALLBACK_TEXT
        checked = screen(guardrail, text, Source.OUTPUT, timeout_s=settings.guardrail_timeout_s)
        if checked.blocked:
            text = OFF_LIMITS_TEXT
        message = AIMessage(content=text, additional_kwargs={**stamp(), "citations": []})
        return {
            "messages": [message],
            "reply": text,
            "citations": [],
            "guard_blocked": checked.blocked,
            "guard_failed": state["guard_failed"] or checked.failed,
        }

    def respond(state: ChatState) -> dict:
        sources = [SOURCE_ADAPTER.validate_python(item) for item in state["sources"]]
        background = [Background.model_validate(item) for item in state["background"]]
        gentle = state["action"] == Action.CONTINUE_GENTLE.value
        if state["mode"] == Mode.FRIEND.value:
            return respond_as_friend(state, sources, gentle)
        messages = [
            SystemMessage(
                content=system_prompt(gentle=gentle, sources=sources, background=background)
            ),
            *state["messages"],
        ]
        model = llm.with_structured_output(ReplyDraft)
        draft = model.invoke(messages)
        verdict = check(draft, sources)
        if verdict.feedback is not None:
            # One retry. The model sees its own reply and exactly what was wrong with it.
            retry = [
                *messages,
                AIMessage(content=draft.text or "(no reply)"),
                HumanMessage(content=verdict.feedback),
            ]
            draft = model.invoke(retry)
            verdict = check(draft, sources)

        cited: list[str] = []
        text = FALLBACK_TEXT
        if verdict.feedback is None:
            text, cited = verdict.text, verdict.cited_ids
        citations = [source.model_dump() for source in sources if source.id in cited]
        # The output check runs on the reply the user would see. A blocked reply is replaced, and
        # its citations go with it, so the saved message and the reply always match.
        checked = screen(guardrail, text, Source.OUTPUT, timeout_s=settings.guardrail_timeout_s)
        if checked.blocked:
            text, citations = OFF_LIMITS_TEXT, []
        message = AIMessage(
            content=text,
            additional_kwargs={**stamp(), "citations": citations},
        )
        return {
            "messages": [message],
            "reply": text,
            "citations": citations,
            "guard_blocked": checked.blocked,
            "guard_failed": state["guard_failed"] or checked.failed,
        }

    def route(state: ChatState) -> str:
        if state["action"] == Action.STOP.value:
            return "stop"
        if state["guard_blocked"]:
            return "prompt_attack"
        return "retrieve"

    builder = StateGraph(ChatState)
    builder.add_node("safety", safety)
    builder.add_node("guard_input", guard_input)
    builder.add_node("gate", gate)
    builder.add_node("stop", stop)
    builder.add_node("prompt_attack", prompt_attack)
    builder.add_node("retrieve", retrieve)
    builder.add_node("respond", respond)
    builder.add_edge(START, "safety")
    builder.add_edge(START, "guard_input")
    builder.add_edge(["safety", "guard_input"], "gate")  # waits for both branches
    builder.add_conditional_edges(
        "gate",
        route,
        {"stop": "stop", "prompt_attack": "prompt_attack", "retrieve": "retrieve"},
    )
    builder.add_edge("retrieve", "respond")
    builder.add_edge("stop", END)
    builder.add_edge("prompt_attack", END)
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)
