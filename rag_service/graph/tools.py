"""OpenAI 흐름의 검색 툴."""

from typing import Annotated, Any

from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState

from rag_service.grouping import GroupingResult
from rag_service.retrieval import NoticeRetriever


def make_search_tool(retriever: NoticeRetriever) -> BaseTool:
    """`search_notices` 툴을 만든다.

    LLM이 넘긴 `query`는 쓰지 않는다. 상태의 `search_query`(질문 원문 또는
    앞 질문 + 지금 질문)로 검색한다(설계서 4.2).

    Args:
        retriever: 검색 객체.

    Returns:
        `content_and_artifact` 형식의 툴. 내용은 근거 글, 산출물은 묶기 결과다.
    """

    @tool("search_notices", response_format="content_and_artifact")
    def search_notices(
        query: str, state: Annotated[dict[str, Any], InjectedState]
    ) -> tuple[str, GroupingResult]:
        """지원사업 공고를 검색해 번호가 붙은 근거 글을 돌려준다.

        Args:
            query: 검색어(실제 검색은 사용자 질문으로 수행된다).
        """
        retrieval = retriever.retrieve(
            state["search_query"], state.get("numbering") or {}
        )
        return retrieval.evidence_text, retrieval.grouping

    return search_notices
