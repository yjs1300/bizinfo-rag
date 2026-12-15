"""API 요청·응답 모델 (설계 개요 3.4.3).

유사도·거리 같은 검색 점수는 응답에 넣지 않는다.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    """`POST /api/ask` 요청.

    Attributes:
        question: 질문. 앞뒤 공백을 제거한 뒤 1~500자.
        session_id: 이어서 질문을 묶는 세션 ID. 1~100자.
    """

    question: str = Field(min_length=1, max_length=500)
    session_id: str = Field(min_length=1, max_length=100)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: object) -> object:
        """길이 검사 전에 질문의 앞뒤 공백을 제거한다.

        Args:
            value: 입력된 질문 값.

        Returns:
            문자열이면 공백을 제거한 값, 아니면 그대로.
        """
        if isinstance(value, str):
            return value.strip()
        return value


class Citation(BaseModel):
    """답변 근거(출처) 한 건."""

    n: int
    announcement_id: str
    chunk_id: str
    title: str
    agency: str | None
    field: str | None
    snippet: str
    page_no: int | None


class NoticeCard(BaseModel):
    """관련 공고 카드."""

    announcement_id: str
    title: str
    agency: str | None
    category: str | None
    status: Literal["upcoming", "open", "soon"]
    d_day: str | None
    apply_start: str | None
    apply_end: str | None
    cited_n: int | None


class AskResponse(BaseModel):
    """`POST /api/ask` 응답."""

    answer_type: Literal["rag", "no_answer", "error"]
    answer: str
    answer_lines: list[str]
    citations: list[Citation]
    notices: list[NoticeCard]
    latency_ms: int
    error_message: str | None


class BodyChunk(BaseModel):
    """공고 상세 본문의 청크 한 건."""

    chunk_id: str
    seq: int
    section_title: str | None
    text: str
    is_evidence: bool


class NoticeDetail(BaseModel):
    """`GET /api/notices/{announcement_id}` 응답."""

    announcement_id: str
    title: str
    agency: str | None
    apply_start: str | None
    apply_end: str | None
    status: Literal["upcoming", "open", "soon"]
    target_text: str | None
    regions: list[str]
    category: str | None
    source_url: str | None
    body: list[BodyChunk]


class LineageRows(BaseModel):
    """계보의 RDB 행 묶음. 사업개요 청크는 `documents`가 `None`이다."""

    document_chunks: dict
    documents: dict | None
    announcements: dict


class LineageResponse(BaseModel):
    """`GET /api/lineage/{chunk_id}` 응답."""

    announcement: dict[str, str]
    qdrant: dict | None
    rdb: LineageRows
