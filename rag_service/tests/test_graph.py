"""LLM별 그래프 테스트. 가짜 검색 함수와 가짜 채팅 모델만 쓴다."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langgraph.checkpoint.memory import MemorySaver

from rag_service.graph.builder import build_graph
from rag_service.grouping import NoticeGrouper
from rag_service.prompts import PromptBuilder
from rag_service.retrieval import Retrieval
from rag_service.schemas import AskResponse
from rag_service.search.base import ChunkHit
from rag_service.settings import Settings

ANSWER = "관련 공고는 1건입니다.\n- A 사업: 대상은 소상공인입니다. [1]"


def tool_call(call_id: str) -> AIMessage:
    """search_notices 호출을 요구하는 응답을 새로 만든다(메시지 ID 중복 방지)."""
    return AIMessage(
        content="",
        tool_calls=[{"name": "search_notices", "args": {"query": "무시됨"}, "id": call_id}],
    )


class FakeChat(GenericFakeChatModel):
    """정해진 응답을 차례로 돌려주고 받은 메시지를 기록하는 가짜 채팅 모델."""

    calls: list[list[BaseMessage]] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChat":
        """툴을 묶지 않고 자신을 돌려준다."""
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        """받은 메시지를 기록하고 다음 응답을 돌려준다."""
        self.calls.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


class FakeRetriever:
    """고정 청크를 공고별로 묶어 돌려주고 받은 검색어를 기록하는 가짜 검색 함수."""

    def __init__(self) -> None:
        """기록 목록과 묶기 객체를 만든다."""
        self.queries: list[str] = []
        self._grouper = NoticeGrouper()
        self._prompts = PromptBuilder()
        self._hits = [
            ChunkHit(
                chunk_id="c1",
                announcement_id="A",
                title="A 사업",
                organization="기관",
                category="분야",
                apply_end=date(2099, 1, 1),
                source_url=None,
                section_title="지원대상",
                page_no=1,
                content="소상공인 대상",
                distance=0.1,
            )
        ]

    def retrieve(self, query: str, numbering: dict[str, int]) -> Retrieval:
        """검색어를 기록하고 고정 결과를 묶어 돌려준다."""
        self.queries.append(query)
        grouping = self._grouper.group(self._hits, numbering)
        text = self._prompts.format_evidence(grouping.evidence)
        return Retrieval(evidence_text=text, grouping=grouping)


def make_model(*messages: AIMessage) -> FakeChat:
    """주어진 응답을 차례로 돌려주는 가짜 모델을 만든다."""
    iterator: Iterator[AIMessage] = iter(messages)
    return FakeChat(messages=iterator, calls=[])


def make_graph(provider: str, model: FakeChat, retriever: FakeRetriever) -> Any:
    """공급자에 맞는 그래프를 메모리 체크포인터로 만든다."""
    env = {"LLM_PROVIDER": provider, "OPENAI_API_KEY": "test-key"}
    return build_graph(
        Settings.from_env(env), retriever, model, PromptBuilder(), MemorySaver()
    )


def ask(graph: Any, question: str, session: str = "s1") -> AskResponse:
    """질문 한 건을 보내고 응답을 모델로 되살린다."""
    config = {"configurable": {"thread_id": session}}
    result = graph.invoke({"question": question}, config=config)
    return AskResponse.model_validate(result["response"])


def test_qwen_flow() -> None:
    """Qwen 흐름: 검색 후 답하면 rag, 출처 1건(청크 1개)."""
    retriever = FakeRetriever()
    graph = make_graph("qwen", make_model(AIMessage(ANSWER)), retriever)
    response = ask(graph, "소상공인 지원은?")
    assert response.answer_type == "rag"
    assert response.answer_lines == ["A 사업: 대상은 소상공인입니다. [1]"]
    assert len(response.citations) == 1
    assert [n.cited_n for n in response.notices] == [1]
    assert retriever.queries == ["소상공인 지원은?"]


def test_openai_flow_with_tool() -> None:
    """OpenAI 흐름: 툴 호출 뒤 답하면 rag. LLM의 query 인자는 무시된다."""
    retriever = FakeRetriever()
    graph = make_graph("openai", make_model(tool_call("t1"), AIMessage(ANSWER)), retriever)
    response = ask(graph, "소상공인 지원은?")
    assert response.answer_type == "rag"
    assert len(response.citations) == 1
    assert retriever.queries == ["소상공인 지원은?"]


def test_openai_no_tool_is_no_answer() -> None:
    """툴 없이 바로 답하면 답을 버리고 no_answer."""
    graph = make_graph("openai", make_model(AIMessage(ANSWER)), FakeRetriever())
    response = ask(graph, "안녕")
    assert response.answer_type == "no_answer"
    assert response.citations == []


def test_openai_tool_cap() -> None:
    """툴을 계속 요구해도 검색은 2번만 실행되고 응답이 나온다."""
    retriever = FakeRetriever()
    model = make_model(tool_call("t1"), tool_call("t2"), AIMessage(ANSWER))
    response = ask(make_graph("openai", model, retriever), "소상공인 지원은?")
    assert len(retriever.queries) == 2
    assert response.answer_type == "rag"
    assert len(response.citations) == 1
    assert len(response.notices) == 1


def test_follow_up_query() -> None:
    """같은 session의 두 번째 질문은 검색어가 '앞 질문 + 지금 질문'이고 앞 대화가 LLM에 간다."""
    retriever = FakeRetriever()
    model = make_model(AIMessage(ANSWER), AIMessage(ANSWER))
    graph = make_graph("qwen", model, retriever)
    ask(graph, "첫 질문")
    ask(graph, "둘째 질문")
    assert retriever.queries == ["첫 질문", "첫 질문 둘째 질문"]
    second_call_text = "\n".join(str(m.content) for m in model.calls[1])
    assert "첫 질문" in second_call_text
    assert ANSWER in second_call_text


def test_follow_up_query_openai() -> None:
    """OpenAI 흐름도 두 번째 질문의 검색어가 '앞 질문 + 지금 질문'이다."""
    retriever = FakeRetriever()
    model = make_model(
        tool_call("t1"), AIMessage(ANSWER), tool_call("t2"), AIMessage(ANSWER)
    )
    graph = make_graph("openai", model, retriever)
    ask(graph, "첫 질문")
    response = ask(graph, "둘째 질문")
    assert retriever.queries == ["첫 질문", "첫 질문 둘째 질문"]
    assert response.answer_type == "rag"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
