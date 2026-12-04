"""The chat graph: safety first, then the fixed stop text, or retrieve sources and a verified reply.

One run handles one user message. The caller adds the message to the state, and the checkpointer
keeps the whole conversation under the week's thread id. A stop never calls the model or the
knowledge service.
"""

from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph

from app.agent.prompts import FALLBACK_TEXT, system_prompt
from app.agent.retrieval import SOURCE_ADAPTER, Background, gather, recall
from app.agent.verify import ReplyDraft, check
from app.clock import Clock
from app.knowledge_client import KnowledgeClient
from app.memories import MemoryService
from app.safety.classifier import Classifier, Level, Turn
from app.safety.decision import Action, assess
from app.safety.texts import IMMINENT_LINE, STOP_TEXT
from app.settings import Settings


class ChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    careful_mode: bool  # the part's careful mode when the message arrived (set by the caller)
    user_id: str  # whose answers the retrieve node reads (set by the caller)
    action: str  # an Action value, set by the safety node
    level: str | None  # a Level value, or None when the classifier failed (set by the safety node)
    sources: list[dict]  # the research and memory sources the model may cite this turn (retrieve)
    background: list[dict]  # the Background dicts the model may use, never cite (set by retrieve)
    citations: list[dict]  # the source dicts this reply cites; empty for a stop (set by respond)
    reply: str  # the text this turn shows the user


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


def build_chat_graph(
    *,
    llm: BaseChatModel,
    classifier: Classifier,
    knowledge: KnowledgeClient,
    memories: MemoryService,
    checkpointer: BaseCheckpointSaver,
    clock: Clock,
    settings: Settings,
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
        # Sources, background and citations are per message: each turn starts empty.
        return {
            "action": assessment.action.value,
            "level": assessment.level.value if assessment.level is not None else None,
            "sources": [],
            "background": [],
            "citations": [],
        }

    def stop(state: ChatState) -> dict:
        text = STOP_TEXT
        if state["level"] == Level.IMMINENT.value:
            text = f"{STOP_TEXT}\n{IMMINENT_LINE}"
        return {"messages": [AIMessage(content=text, additional_kwargs=stamp())], "reply": text}

    def retrieve(state: ChatState) -> dict:
        query = text_of(state["messages"][-1])
        found = gather(knowledge, settings, user_id=state["user_id"], query=query)
        remembered = recall(memories, settings, user_id=state["user_id"], query=query)
        return {
            "sources": [source.model_dump() for source in [*found.sources, *remembered]],
            "background": [item.model_dump() for item in found.background],
        }

    def respond(state: ChatState) -> dict:
        sources = [SOURCE_ADAPTER.validate_python(item) for item in state["sources"]]
        background = [Background.model_validate(item) for item in state["background"]]
        gentle = state["action"] == Action.CONTINUE_GENTLE.value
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
        message = AIMessage(
            content=text,
            additional_kwargs={**stamp(), "citations": citations},
        )
        return {"messages": [message], "reply": text, "citations": citations}

    def route(state: ChatState) -> str:
        return "stop" if state["action"] == Action.STOP.value else "retrieve"

    builder = StateGraph(ChatState)
    builder.add_node("safety", safety)
    builder.add_node("stop", stop)
    builder.add_node("retrieve", retrieve)
    builder.add_node("respond", respond)
    builder.add_edge(START, "safety")
    builder.add_conditional_edges("safety", route, {"stop": "stop", "retrieve": "retrieve"})
    builder.add_edge("retrieve", "respond")
    builder.add_edge("stop", END)
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)
