"""The chat graph: the safety node and the guardrail's input check run side by side. A stop wins;
then a blocked message gets its fixed text; otherwise retrieve sources and write a verified reply,
which the guardrail's output check passes before the user sees it.

One run handles one user message. The caller adds the message to the state, and the checkpointer
keeps the whole conversation under the week's thread id. A stop or a blocked message never calls
the model or the knowledge service.
"""

import logging
from collections.abc import Sequence
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from wingmate_common.feelings import feeling

from app.agent.prompts import FALLBACK_TEXT, OPENING_REPLIES, Opening, system_prompt
from app.agent.retrieval import SOURCE_ADAPTER, Background, MemorySource, gather, recall
from app.agent.verify import ReplyDraft, check, strip_memory_markers
from app.clock import Clock
from app.depth import Depth, next_depth
from app.guardrail import (
    BLOCKED_INPUT_TEXT,
    OFF_LIMITS_TEXT,
    Guardrail,
    Source,
    prompt_attack_text,
    screen,
)
from app.knowledge_client import KnowledgeClient
from app.listening import (
    LISTENING_PHASES,
    SLOT_ORDER,
    Listening,
    Phase,
    Reaction,
    Slot,
    missing,
    next_listening,
)
from app.listening import phase as phase_of
from app.memories import MemoryService
from app.safety.classifier import Classifier, Turn
from app.safety.decision import Action, assess
from app.safety.texts import STOP_TEXT
from app.settings import Settings


logger = logging.getLogger(__name__)

# The model gets one try and one retry for a model error or a missing answer. After that the turn is
# busy: nothing is written for it (see ModelBusy).
MODEL_ATTEMPTS = 2


class ModelBusy(Exception):
    """The model failed on every attempt. The turn writes nothing; the user's message stays in the
    app's box so they can send it again."""


def ask(llm: BaseChatModel, messages: list[BaseMessage]) -> ReplyDraft:
    """One structured reply from the model. A model or validation error, or no answer at all (no
    tool result), gets one more try. After the last failed try, ModelBusy.

    Only the exception's type is logged: its message could contain user text.
    """
    structured = llm.with_structured_output(ReplyDraft)
    for _ in range(MODEL_ATTEMPTS):
        try:
            draft = structured.invoke(messages)
        except Exception as exc:  # a model or validation error: the next try, or ModelBusy
            logger.warning("model call failed (%s): the reply is tried again", type(exc).__name__)
            continue
        if draft is not None:
            return draft
        logger.warning("model gave no reply: the reply is tried again")
    raise ModelBusy()


class ChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    careful_mode: bool  # the part's careful mode when the message arrived (set by the caller)
    user_id: str  # whose answers the retrieve node reads (set by the caller)
    address_form: str  # m, f or p: how the reply addresses the user (set by the caller)
    part_id: str  # the part this message belongs to (set by the caller)
    depth: str | None  # the depth of the part, "light" or "deep" (set by the safety node)
    light_streak: int  # light classifications in a row while the part is deep (safety node)
    depth_part: str | None  # the part that depth and light_streak belong to (safety node)
    needs_library: bool  # the message needs research and the questionnaire (set by the safety node)
    action: str  # an Action value, set by the safety node
    level: str | None  # a Level value, or None when the classifier failed (set by the safety node)
    sources: list[dict]  # the research and memory sources the model may cite this turn (retrieve)
    context_memories: list[dict]  # memories a light reply knows but never cites (retrieve)
    background: list[dict]  # the Background dicts the model may use, never cite (set by retrieve)
    citations: list[dict]  # the source dicts this reply cites; empty for a stop (set by respond)
    reply: str  # the text this turn shows the user
    guard_blocked: bool  # the guardrail blocked this turn's message or reply (guard_input, respond)
    guard_failed: bool  # a guardrail check failed and the turn went on (guard_input, respond)
    wrap_up: bool  # the last 10 minutes apply to this turn (set by the caller, see app.chat)
    agreed_task: str  # the one task the user agreed to in a wrap-up, kept for the week (respond)
    # The listen-first state of the part, for a deep part (safety node). listen_part is the part it
    # belongs to; listen_phase is this turn's Phase value, None when the part is light.
    listen_part: str | None
    listen_phase: str | None
    listen_slots: list[str]  # the slots heard so far in the part, as Slot values
    listen_messages: int  # the deep messages of the part so far
    listen_solving: bool  # the user asked for help in this part
    missing_slots: list[str]  # the slots not heard yet, as Slot values, in order
    reaction: str  # the Reaction of this message (safety node)
    gave_advice: bool  # the reply the user sees gives advice (respond); False otherwise
    # The next-talk background of the part (set on its first message by app.chat): a dict with
    # topics, feelings (ids) and task (the week's open task text, or None). opening_part says which
    # part it belongs to, so a later part never reads an earlier part's background.
    opening: dict | None
    opening_part: str | None
    # How the week's task went, as this turn's reply reports it (respond); None when not reported.
    task_report: str | None  # "done" or "skipped"
    task_report_text: str | None  # the user's own words for that report (the message that said it)
    # The user's own card preferences for the part, taken with the next-talk context on its first
    # message: {"helped": [ids], "not_helped": [ids]}. card_prefs_part says which part it is for.
    card_prefs: dict | None
    card_prefs_part: str | None


RECENT_USER_MESSAGES = 3  # a short follow-up keeps the topic of the messages before it
SEARCH_QUERY_MAX_CHARS = 1000  # knowledge-service accepts at most 1000 characters
UNDERSTANDING = "understanding"  # the card type searched while the persona is still listening


def search_query(messages: list[BaseMessage]) -> str:
    """The text the research and memory searches use: the user's last few messages, oldest first.

    Only user messages count. When the text is too long, the newest part is kept.
    """
    user_texts = [text_of(message) for message in messages if isinstance(message, HumanMessage)]
    query = "\n".join(user_texts[-RECENT_USER_MESSAGES:])
    return query[-SEARCH_QUERY_MAX_CHARS:]


# Texts the app writes into the thread as if they were the user's message: not the user's words.
APP_TEXTS_AS_USER = frozenset({BLOCKED_INPUT_TEXT})


def classifier_context(earlier: Sequence[BaseMessage], window: int) -> list[Turn]:
    """The safety classifier's background: the user's own earlier messages of the week, oldest
    first, the last `window` of them. `earlier` is the thread without the message being judged.

    The assistant's replies are left out, with the stop, help and guardrail texts they hold.
    Check-in answers never reach the thread (app.safety.crisis keeps them in the database), and the
    blocked-input placeholder is not the user's words. So the classifier reads only what the user
    wrote. The eval script builds its live cases with this same function.
    """
    texts = [text_of(message) for message in earlier if isinstance(message, HumanMessage)]
    kept = [text for text in texts if text not in APP_TEXTS_AS_USER]
    return [Turn(role="user", text=text) for text in kept[max(0, len(kept) - window) :]]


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


def opening_of(state: ChatState) -> Opening | None:
    """The next-talk background of this message's part, as the prompt uses it; None if none.

    Only the part the background was taken for: another part's background is never used.
    """
    value = state.get("opening")
    if not value or state.get("opening_part") != state.get("part_id"):
        return None
    labels = [feeling(item).label for item in value.get("feelings", []) if _is_feeling(item)]
    return Opening(topics=value.get("topics") or "", feelings=labels, task=value.get("task"))


def prefs_of(state: ChatState) -> tuple[list[int], list[int]]:
    """The user's helped and not-helped cards for this message's part; empty for another part.

    They order the research search and nothing else (see knowledge-service's search)."""
    value = state.get("card_prefs")
    if not value or state.get("card_prefs_part") != state.get("part_id"):
        return [], []
    return list(value.get("helped", [])), list(value.get("not_helped", []))


def _is_feeling(item: str) -> bool:
    try:
        feeling(item)
    except ValueError:
        return False
    return True


def part_message_count(state: ChatState) -> int:
    """How many user messages of this message's part are in the conversation, this one included."""
    part_id = state.get("part_id")
    return sum(
        1
        for message in state["messages"]
        if isinstance(message, HumanMessage) and message.additional_kwargs.get("part_id") == part_id
    )


def part_reply_count(state: ChatState) -> int:
    """How many assistant replies this message's part already has, before this turn's reply. Only
    this part counts: the week's earlier parts share the thread and are skipped."""
    part_id = state.get("part_id")
    return sum(
        1
        for message in state["messages"]
        if isinstance(message, AIMessage) and message.additional_kwargs.get("part_id") == part_id
    )


def listening_now(state: ChatState) -> Phase | None:
    """This turn's listening phase, None when the part is light or the safety node has not run."""
    value = state.get("listen_phase")
    return Phase(value) if value else None


def listening_update(
    state: ChatState,
    *,
    part_id: str,
    depth: Depth,
    slots: frozenset[Slot],
    reaction: Reaction,
) -> dict:
    """The listen-first state after this message (app.listening).

    Only a deep part listens. A part starts over when the stored state belongs to another part, or
    when the part was light before this message. A light message clears the state.
    """
    if depth is Depth.LIGHT:
        return {
            "listen_part": part_id,
            "listen_phase": None,
            "listen_slots": [],
            "listen_messages": 0,
            "listen_solving": False,
            "missing_slots": [],
        }
    previous = None
    if state.get("listen_part") == part_id and listening_now(state) is not None:
        previous = Listening(
            slots=frozenset(Slot(value) for value in state.get("listen_slots", [])),
            messages=state.get("listen_messages", 0),
            solving=state.get("listen_solving", False),
        )
    listening = next_listening(previous, slots, reaction)
    return {
        "listen_part": part_id,
        "listen_phase": phase_of(listening).value,
        "listen_slots": [slot.value for slot in SLOT_ORDER if slot in listening.slots],
        "listen_messages": listening.messages,
        "listen_solving": listening.solving,
        "missing_slots": [slot.value for slot in missing(listening)],
    }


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

    def stamp(state: ChatState) -> dict[str, str | None]:
        return {"created_at": clock().isoformat(), "part_id": state.get("part_id")}

    def safety(state: ChatState) -> dict:
        *earlier, current = state["messages"]
        context = classifier_context(earlier, settings.safety_context_messages)
        assessment = assess(
            text_of(current),
            context,
            careful_mode=state["careful_mode"],
            classifier=classifier,
        )
        # The depth follows the messages of the part (hysteresis, see app.depth). A new part starts
        # over, and a stop still counts as a classified message. needs_library is per message.
        part_id = state.get("part_id")
        same_part = state.get("depth_part") == part_id
        previous = Depth(state["depth"]) if same_part and state.get("depth") else None
        streak = state.get("light_streak", 0) if same_part else 0
        depth, streak = next_depth(previous, streak, assessment.depth)
        # The user's message keeps the classifier's reaction (the transcript reads it). Same id, so
        # the reducer replaces the stored message rather than adding one.
        stamped = HumanMessage(
            content=current.content,
            id=current.id,
            additional_kwargs={**current.additional_kwargs, "reaction": assessment.reaction.value},
        )
        # Sources, background, memories, citations and advice are per message, so each turn
        # starts empty.
        return {
            "messages": [stamped],
            "action": assessment.action.value,
            "level": assessment.level.value if assessment.level is not None else None,
            "depth": depth.value,
            "light_streak": streak,
            "depth_part": part_id,
            "needs_library": assessment.needs_library,
            "reaction": assessment.reaction.value,
            **listening_update(
                state,
                part_id=part_id,
                depth=depth,
                slots=assessment.slots,
                reaction=assessment.reaction,
            ),
            "sources": [],
            "context_memories": [],
            "background": [],
            "citations": [],
            "gave_advice": False,
            "task_report": None,
            "task_report_text": None,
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
        text = prompt_attack_text(state["address_form"])  # fixed text, and no model call
        message = AIMessage(content=text, additional_kwargs=stamp(state))
        return {
            "messages": [*blocked_input_update(state), message],
            "reply": text,
            "citations": [],
        }

    def stop(state: ChatState) -> dict:
        text = STOP_TEXT  # the same for a current risk and an imminent one
        message = AIMessage(content=text, additional_kwargs=stamp(state))
        return {"messages": [*blocked_input_update(state), message], "reply": text}

    def retrieve(state: ChatState) -> dict:
        query = search_query(state["messages"])
        remembered = recall(memories, settings, user_id=state["user_id"], query=query)
        # The library (research and the questionnaire answers) is asked for only when the message
        # needs it: no knowledge-service call otherwise. Memories are always asked for.
        research, background = [], []
        if state["needs_library"]:
            # While the persona is still listening, only the understanding cards may be used: no
            # solution card reaches the user before they have asked for help.
            listening = listening_now(state) in LISTENING_PHASES
            helped, not_helped = prefs_of(state)
            found = gather(
                knowledge,
                settings,
                user_id=state["user_id"],
                query=query,
                types=[UNDERSTANDING] if listening else None,
                helped_cards=helped,
                not_helped_cards=not_helped,
                address_form=state["address_form"],
            )
            research, background = found.sources, found.background
        if state["depth"] == Depth.DEEP.value:
            # Deep: the memories are sources, so the reply may cite them.
            sources, context = [*research, *remembered], []
        else:
            # Light: the memories are context only. A light reply never cites them.
            sources, context = research, remembered
        return {
            "sources": [source.model_dump() for source in sources],
            "context_memories": [memory.model_dump() for memory in context],
            "background": [item.model_dump() for item in background],
        }

    def respond(state: ChatState) -> dict:
        sources = [SOURCE_ADAPTER.validate_python(item) for item in state["sources"]]
        memories = [MemorySource.model_validate(item) for item in state["context_memories"]]
        background = [Background.model_validate(item) for item in state["background"]]
        gentle = state["action"] == Action.CONTINUE_GENTLE.value
        # The wrap-up only on a plain turn: a gentle check-in or a distress message is listened to.
        wrap_up = state.get("wrap_up", False) and state["action"] == Action.CONTINUE.value
        opening = opening_of(state)
        first_turn = opening is not None and part_message_count(state) == 1
        opening_reply = part_reply_count(state) < OPENING_REPLIES
        messages = [
            SystemMessage(
                content=system_prompt(
                    depth=Depth(state["depth"]),
                    gentle=gentle,
                    sources=sources,
                    memories=memories,
                    background=background,
                    wrap_up=wrap_up,
                    listen_phase=listening_now(state),
                    missing=[Slot(value) for value in state.get("missing_slots", [])],
                    opening=opening,
                    first_turn=first_turn,
                    opening_reply=opening_reply,
                    address_form=state["address_form"],
                )
            ),
            *state["messages"],
        ]
        draft = ask(llm, messages)
        verdict = check(draft, sources)
        if verdict.feedback is not None:
            # One retry. The model sees its own reply and exactly what was wrong with it.
            retry = [
                *messages,
                AIMessage(content=draft.text or "(no reply)"),
                HumanMessage(content=verdict.feedback),
            ]
            draft = ask(llm, retry)
            verdict = check(draft, sources)

        cited: list[str] = []
        text = FALLBACK_TEXT
        if verdict.feedback is None:
            # A memory marker that reached the text is removed; the cited ids are kept as they are.
            text, cited = strip_memory_markers(verdict.text), verdict.cited_ids
        citations = [source.model_dump() for source in sources if source.id in cited]
        # The output check runs on the reply the user would see. A blocked reply is replaced, and
        # its citations go with it, so the saved message and the reply always match.
        checked = screen(guardrail, text, Source.OUTPUT, timeout_s=settings.guardrail_timeout_s)
        if checked.blocked:
            text, citations = OFF_LIMITS_TEXT, []
        message = AIMessage(
            content=text,
            additional_kwargs={**stamp(state), "citations": citations},
        )
        # Advice counts only in the reply the user sees: not in a fallback, not when blocked.
        gave_advice = draft.gives_advice and verdict.feedback is None and not checked.blocked
        update: dict = {
            "messages": [message],
            "reply": text,
            "citations": citations,
            "guard_blocked": checked.blocked,
            "guard_failed": state["guard_failed"] or checked.failed,
            "gave_advice": gave_advice,
        }
        # Only a reply the user sees keeps the task. A fallback or blocked reply keeps the old one.
        agreed = (draft.agreed_task or "").strip()
        if wrap_up and agreed and verdict.feedback is None and not checked.blocked:
            update["agreed_task"] = agreed
        # A task report only when the part had an open task to report on, and the reply the user
        # sees is delivered. The user's words are kept with it: they are what said how it went.
        reported = draft.task_report
        delivered = verdict.feedback is None and not checked.blocked
        if reported and delivered and opening is not None and opening.task:
            update["task_report"] = reported
            update["task_report_text"] = text_of(state["messages"][-1])
        return update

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
