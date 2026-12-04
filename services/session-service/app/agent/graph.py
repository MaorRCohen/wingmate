"""The chat graph: safety first, then either the fixed stop text or one model reply.

One run handles one user message. The caller adds the message to the state, and the checkpointer
keeps the whole conversation under the week's thread id. A stop never calls the model.
"""

from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph

from app.agent.prompts import GENTLE_ADDITION, SYSTEM_PROMPT
from app.clock import Clock
from app.safety.classifier import Classifier, Level, Turn
from app.safety.decision import Action, assess
from app.safety.texts import IMMINENT_LINE, STOP_TEXT
from app.settings import Settings


class ChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    careful_mode: bool  # the part's careful mode when the message arrived (set by the caller)
    action: str  # an Action value, set by the safety node
    level: str | None  # a Level value, or None when the classifier failed (set by the safety node)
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
        return {
            "action": assessment.action.value,
            "level": assessment.level.value if assessment.level is not None else None,
        }

    def stop(state: ChatState) -> dict:
        text = STOP_TEXT
        if state["level"] == Level.IMMINENT.value:
            text = f"{STOP_TEXT}\n{IMMINENT_LINE}"
        return {"messages": [AIMessage(content=text, additional_kwargs=stamp())], "reply": text}

    def respond(state: ChatState) -> dict:
        system = SYSTEM_PROMPT
        if state["action"] == Action.CONTINUE_GENTLE.value:
            system = f"{SYSTEM_PROMPT}\n\n{GENTLE_ADDITION}"
        answer = llm.invoke([SystemMessage(content=system), *state["messages"]])
        text = text_of(answer)
        return {"messages": [AIMessage(content=text, additional_kwargs=stamp())], "reply": text}

    def route(state: ChatState) -> str:
        return "stop" if state["action"] == Action.STOP.value else "respond"

    builder = StateGraph(ChatState)
    builder.add_node("safety", safety)
    builder.add_node("stop", stop)
    builder.add_node("respond", respond)
    builder.add_edge(START, "safety")
    builder.add_conditional_edges("safety", route, {"stop": "stop", "respond": "respond"})
    builder.add_edge("stop", END)
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)
