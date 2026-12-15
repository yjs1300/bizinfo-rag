"""API 테스트. 가짜 그래프·저장소만 쓴다(DB·모델 없음)."""

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException

from rag_service.main import create_app
from rag_service.routes import Services
from rag_service.schemas import (
    AskResponse,
    Citation,
    LineageResponse,
    LineageRows,
    NoticeDetail,
)

_CITATION = Citation(
    n=1,
    announcement_id="A1",
    chunk_id="C1",
    title="공고",
    agency=None,
    field=None,
    snippet="s",
    page_no=None,
)
_RESPONSE = AskResponse(
    answer_type="rag",
    answer="답 [1]",
    answer_lines=["답 [1]"],
    citations=[_CITATION],
    notices=[],
    latency_ms=0,
    error_message=None,
)


class FakeGraph:
    """고정 응답이나 예외를 내는 가짜 그래프."""

    def __init__(self, error: Exception | None = None) -> None:
        """가짜 그래프를 만든다."""
        self.error = error
        self.calls: list[tuple[dict, dict]] = []

    def invoke(self, state: dict, config: dict) -> dict[str, Any]:
        """호출을 기록하고 응답 상태를 돌려준다."""
        self.calls.append((state, config))
        if self.error:
            raise self.error
        return {"response": _RESPONSE.model_dump(), "tool_calls": 2}


class FakeRepository:
    """항상 '없음'을 돌려주는 가짜 저장소."""

    def get_notice(self, *args: object) -> NoticeDetail | None:
        """없음."""
        return None

    def get_lineage(self, chunk_id: str) -> LineageResponse | None:
        """`FOUND`만 있다고 답한다."""
        if chunk_id != "FOUND":
            return None
        return LineageResponse(
            announcement={"announcement_id": "A1", "title": "t"},
            qdrant=None,
            rdb=LineageRows(document_chunks={}, documents=None, announcements={}),
        )


def _client(graph: FakeGraph | None = None) -> tuple[TestClient, FakeGraph]:
    """가짜 서비스로 앱과 클라이언트를 만든다."""
    graph = graph or FakeGraph()
    services = Services(graph=graph, repository=FakeRepository(), llm_provider="qwen")
    return TestClient(create_app(services=services)), graph


def test_ask_ok(caplog: pytest.LogCaptureFixture) -> None:
    """정상 질문은 응답을 돌려주고 session_id를 thread_id로 넘기며 로그에 원문이 없다."""
    client, graph = _client()
    with caplog.at_level(logging.INFO, logger="rag_service.ask"):
        response = client.post(
            "/api/ask", json={"question": " 비밀질문 ", "session_id": "s1"}
        )

    assert response.status_code == 200
    body = response.json()
    assert body["answer_type"] == "rag"
    assert body["latency_ms"] >= 0
    assert graph.calls[0][0] == {"question": "비밀질문"}
    assert graph.calls[0][1] == {"configurable": {"thread_id": "s1"}}
    assert "비밀질문" not in caplog.text
    assert "tool_calls=2" in caplog.text
    assert "cited_ids=['A1']" in caplog.text


@pytest.mark.parametrize("question", ["   ", "", "가" * 501])
def test_ask_blank_422(question: str) -> None:
    """공백뿐이거나 빈 질문, 500자 초과는 422."""
    client, _ = _client()
    response = client.post("/api/ask", json={"question": question, "session_id": "s"})
    assert response.status_code == 422


def test_ask_graph_error_is_200_error() -> None:
    """그래프 예외는 200 + error 응답이고 예외 메시지를 노출하지 않는다."""
    client, _ = _client(FakeGraph(error=RuntimeError("secret detail")))

    response = client.post("/api/ask", json={"question": "q", "session_id": "s"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer_type"] == "error"
    assert body["answer"] == ""
    assert body["answer_lines"] == [] and body["citations"] == []
    assert body["notices"] == []
    assert body["error_message"]
    assert "secret detail" not in body["error_message"]


def test_notice_404() -> None:
    """없는 공고는 404."""
    client, _ = _client()
    assert client.get("/api/notices/NOPE?chunk_ids=a,b").status_code == 404


def test_lineage_404() -> None:
    """없는 청크는 404, 있으면 200."""
    client, _ = _client()
    assert client.get("/api/lineage/NOPE").status_code == 404
    assert client.get("/api/lineage/FOUND").status_code == 200


def test_docs_open() -> None:
    """문서 화면이 열리고 openapi에 세 경로와 AskResponse가 있다."""
    client, _ = _client()
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert {
        "/api/ask",
        "/api/notices/{announcement_id}",
        "/api/lineage/{chunk_id}",
    } <= set(spec["paths"])
    assert "AskResponse" in spec["components"]["schemas"]


def test_module_level_app_is_fastapi() -> None:
    """`uvicorn rag_service.main:app`용 모듈 수준 app이 FastAPI 인스턴스다."""
    from fastapi import FastAPI

    from rag_service.main import app

    assert isinstance(app, FastAPI)


def test_logging_configured_on_import() -> None:
    """모듈을 가져오기만 해도 `rag_service` 로거가 INFO이고 핸들러가 하나다(uvicorn 직접 실행 대비)."""
    from rag_service.main import configure_logging

    package_logger = logging.getLogger("rag_service")
    assert package_logger.level == logging.INFO
    assert len(package_logger.handlers) == 1
    configure_logging()
    assert len(package_logger.handlers) == 1


def test_build_services_fails_when_db_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """DB에 연결할 수 없으면 서비스 생성이 예외로 끝난다(앱이 시작되지 않는다)."""
    import pymysql

    from rag_service.main import build_services

    monkeypatch.setenv("DB_PORT", "3999")
    with pytest.raises(pymysql.err.OperationalError):
        build_services()


@pytest.mark.db
def test_build_services_fails_when_qdrant_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """Qdrant에 연결할 수 없으면 서비스 생성이 예외로 끝난다."""
    from rag_service.main import build_services

    monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:6399")
    with pytest.raises(ResponseHandlingException):
        build_services()


@pytest.mark.db
def test_build_services_warms_up_embedder(monkeypatch: pytest.MonkeyPatch) -> None:
    """서비스를 만들 때 임베딩 모델을 미리 한 번 부른다."""
    from rag_service import main

    embedded: list[str] = []

    class FakeEmbedder:
        """호출을 기록하는 가짜 임베더."""

        def embed(self, text: str) -> list[float]:
            """입력을 기록한다."""
            embedded.append(text)
            return [0.0]

    monkeypatch.setattr(main, "QueryEmbedder", FakeEmbedder)
    monkeypatch.setattr(main, "create_chat_model", lambda settings: object())
    monkeypatch.setattr(main, "build_graph", lambda *args: object())

    services = main.build_services()
    try:
        assert embedded == ["warmup"]
    finally:
        services.database.close()
        services.searcher.close()


def test_lifespan_closes_connections() -> None:
    """앱이 끝나면 서비스가 가진 DB와 검색기를 닫는다."""

    class FakeResource:
        """`close()` 호출을 기록하는 가짜 연결."""

        closed = False

        def close(self) -> None:
            """닫힘을 기록한다."""
            self.closed = True

    database, searcher = FakeResource(), FakeResource()
    services = Services(
        graph=FakeGraph(),  # type: ignore[arg-type]
        repository=FakeRepository(),  # type: ignore[arg-type]
        database=database,  # type: ignore[arg-type]
        searcher=searcher,  # type: ignore[arg-type]
    )
    with TestClient(create_app(services)):
        assert not database.closed
        assert not searcher.closed
    assert database.closed
    assert searcher.closed


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
