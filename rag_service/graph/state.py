"""그래프 상태 정의."""

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from rag_service.grouping import NoticeGroup


class AskState(TypedDict, total=False):
    """질문 한 건을 처리하는 동안(그리고 세션 동안) 쌓이는 상태.

    Attributes:
        messages: 대화 메시지. `add_messages`로 쌓여 세션 내내 유지된다.
        question: 지금 질문.
        last_question: 앞 질문. 이어서 질문의 검색어에 쓴다.
        search_query: 이번 질문의 검색어.
        evidence: 이번 질문에서 모은 근거 공고(번호 있음).
        related: 이번 질문에서 모은 관련 공고.
        numbering: 세션 동안 유지되는 공고 ID별 근거 번호.
        tool_calls: 이번 질문에서 실행한 검색 횟수.
        searched: 이번 질문에서 검색을 한 번이라도 했는지 여부.
        response: 최종 응답. 체크포인터 직렬화를 위해 `AskResponse.model_dump()`
            딕셔너리로 저장한다.
    """

    messages: Annotated[list[BaseMessage], add_messages]
    question: str
    last_question: str | None
    search_query: str
    evidence: list[NoticeGroup]
    related: list[NoticeGroup]
    numbering: dict[str, int]
    tool_calls: int
    searched: bool
    response: dict | None
