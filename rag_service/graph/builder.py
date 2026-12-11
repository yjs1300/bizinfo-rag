"""LLM 공급자에 맞는 그래프를 조립하는 모듈."""

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from rag_service.graph.nodes import AskNodes
from rag_service.graph.state import AskState
from rag_service.graph.tools import make_search_tool
from rag_service.prompts import PromptBuilder
from rag_service.retrieval import NoticeRetriever
from rag_service.settings import Settings


def build_graph(
    settings: Settings,
    retriever: NoticeRetriever,
    chat_model: BaseChatModel,
    prompts: PromptBuilder,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """`llm_provider`에 따라 고정 흐름 또는 툴 흐름 그래프를 만든다.

    Args:
        settings: 실행 설정. `llm_provider`로 그래프를 고른다.
        retriever: 검색 객체.
        chat_model: 채팅 모델.
        prompts: 프롬프트 빌더.
        checkpointer: 세션별 대화를 저장할 체크포인터.

    Returns:
        컴파일된 그래프. `thread_id`에 session_id를 넘겨 호출한다.
    """
    if settings.llm_provider == "openai":
        return _build_tool_graph(retriever, chat_model, prompts, checkpointer)
    return _build_fixed_graph(retriever, chat_model, prompts, checkpointer)


def _build_fixed_graph(
    retriever: NoticeRetriever,
    chat_model: BaseChatModel,
    prompts: PromptBuilder,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """Qwen용 `prepare → search → answer → assemble` 그래프."""
    nodes = AskNodes(retriever, chat_model, prompts)
    graph = StateGraph(AskState)
    graph.add_node("prepare", nodes.prepare)
    graph.add_node("search", nodes.search)
    graph.add_node("answer", nodes.answer)
    graph.add_node("assemble", nodes.assemble)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "search")
    graph.add_edge("search", "answer")
    graph.add_edge("answer", "assemble")
    graph.add_edge("assemble", END)
    return graph.compile(checkpointer=checkpointer)


def _build_tool_graph(
    retriever: NoticeRetriever,
    chat_model: BaseChatModel,
    prompts: PromptBuilder,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """OpenAI용 `prepare → agent ⇄ tools → collect → assemble` 그래프."""
    search_tool = make_search_tool(retriever)
    nodes = AskNodes(retriever, chat_model, prompts, search_tool)
    graph = StateGraph(AskState)
    graph.add_node("prepare", nodes.prepare)
    graph.add_node("agent", nodes.agent)
    graph.add_node("tools", ToolNode([search_tool]))
    graph.add_node("collect", nodes.collect)
    graph.add_node("assemble", nodes.assemble)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "agent")
    graph.add_conditional_edges(
        "agent", nodes.route_after_agent, {"tools": "tools", "assemble": "assemble"}
    )
    graph.add_edge("tools", "collect")
    graph.add_edge("collect", "agent")
    graph.add_edge("assemble", END)
    return graph.compile(checkpointer=checkpointer)
