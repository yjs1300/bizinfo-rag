"""API 라우터 (설계서 7장, 10장)."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException
from langgraph.graph.state import CompiledStateGraph

from rag_service.clock import today
from rag_service.database import Database
from rag_service.repository import NoticeRepository
from rag_service.schemas import (
    AskRequest,
    AskResponse,
    LineageResponse,
    NoticeDetail,
)
from rag_service.search.qdrant import QdrantSearcher

_logger = logging.getLogger("rag_service.ask")


@dataclass(frozen=True)
class Services:
    """라우트가 쓰는 협력 객체 묶음.

    Attributes:
        graph: 컴파일된 질문 처리 그래프.
        repository: 공고 상세·계보 조회 객체.
        llm_provider: 로그에 남길 LLM 공급자 이름.
        database: 종료할 때 닫을 DB. 없으면 닫을 것이 없다.
        searcher: 종료할 때 닫을 검색기. 없으면 닫을 것이 없다.
    """

    graph: CompiledStateGraph
    repository: NoticeRepository
    llm_provider: str = "unknown"
    database: Database | None = None
    searcher: QdrantSearcher | None = None


def create_router(get_services: Callable[[], Services]) -> APIRouter:
    """API 3개를 가진 라우터를 만든다.

    Args:
        get_services: 요청마다 `Services`를 돌려주는 함수.

    Returns:
        `/api` 경로의 라우터.
    """
    router = APIRouter(prefix="/api")

    @router.post("/ask", response_model=AskResponse)
    def ask(request: AskRequest) -> AskResponse:
        """질문에 답한다. 그래프 오류도 200 + `answer_type: error`로 돌려준다."""
        services = get_services()
        started = time.perf_counter()
        tool_calls = 0
        try:
            result = services.graph.invoke(
                {"question": request.question},
                config={"configurable": {"thread_id": request.session_id}},
            )
            tool_calls = result.get("tool_calls", 0) or 0
            response = AskResponse.model_validate(result["response"])
        except Exception as error:  # noqa: BLE001 - 오류도 200 응답으로 돌려준다
            _logger.exception("ask 처리 실패")
            response = _error_response(error)
        latency_ms = int((time.perf_counter() - started) * 1000)
        response = response.model_copy(update={"latency_ms": latency_ms})
        _log_request(request, services.llm_provider, tool_calls, response)
        return response

    @router.get("/notices/{announcement_id}", response_model=NoticeDetail)
    def get_notice(announcement_id: str, chunk_ids: str = "") -> NoticeDetail:
        """공고 상세와 근거 청크(앞뒤 포함) 본문을 돌려준다."""
        ids = [item.strip() for item in chunk_ids.split(",") if item.strip()]
        notice = get_services().repository.get_notice(
            announcement_id, ids, today()
        )
        if notice is None:
            raise HTTPException(status_code=404, detail="공고를 찾을 수 없다")
        return notice

    @router.get("/lineage/{chunk_id}", response_model=LineageResponse)
    def get_lineage(chunk_id: str) -> LineageResponse:
        """청크의 Qdrant 포인트와 RDB 원본 행까지의 계보를 돌려준다."""
        lineage = get_services().repository.get_lineage(chunk_id)
        if lineage is None:
            raise HTTPException(status_code=404, detail="청크를 찾을 수 없다")
        return lineage

    return router


def _error_response(error: Exception) -> AskResponse:
    """예외를 `answer_type: error` 응답으로 바꾼다. 예외 클래스 이름만 담는다."""
    return AskResponse(
        answer_type="error",
        answer="",
        answer_lines=[],
        citations=[],
        notices=[],
        latency_ms=0,
        error_message=(
            "답변을 만드는 중 오류가 발생했습니다. "
            f"잠시 후 다시 시도해 주세요. ({type(error).__name__})"
        ),
    )


def _log_request(
    request: AskRequest, llm_provider: str, tool_calls: int, response: AskResponse
) -> None:
    """요청마다 한 줄을 남긴다. 질문 원문과 키는 남기지 않는다."""
    cited_ids = sorted({citation.announcement_id for citation in response.citations})
    _logger.info(
        "ask session_id=%s question_len=%d llm_provider=%s tool_calls=%d "
        "cited_ids=%s answer_type=%s latency_ms=%d",
        request.session_id,
        len(request.question),
        llm_provider,
        tool_calls,
        cited_ids,
        response.answer_type,
        response.latency_ms,
    )
