"""FastAPI 앱 생성과 실행 진입점."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from qdrant_client import QdrantClient

from rag_service.database import Database
from rag_service.embedder import QueryEmbedder
from rag_service.graph.builder import build_graph, create_checkpointer
from rag_service.grouping import NoticeGrouper
from rag_service.llm import create_chat_model
from rag_service.prompts import PromptBuilder
from rag_service.repository import NoticeRepository
from rag_service.retrieval import NoticeRetriever
from rag_service.routes import Services, create_router
from rag_service.search.qdrant import QdrantSearcher
from rag_service.settings import Settings

_logger = logging.getLogger("rag_service")
_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging() -> None:
    """`rag_service` 로거에 INFO 레벨과 콘솔 핸들러를 한 번만 붙인다.

    `uvicorn rag_service.main:app`이나 Docker로 실행해도 요청 로그가 남도록
    모듈을 가져올 때 호출한다. 이미 핸들러가 있으면 더 붙이지 않는다.
    """
    _logger.setLevel(logging.INFO)
    if not _logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        _logger.addHandler(handler)


configure_logging()


def _check_database(database: Database) -> None:
    """DB에 `SELECT 1`을 한 번 실행해 연결을 확인한다.

    Args:
        database: 확인할 DB.

    Raises:
        pymysql.MySQLError: 연결하거나 질의하지 못하면 그대로 올린다.
    """
    with database.connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")


def build_services() -> Services:
    """설정을 읽어 DB·임베더·검색기·LLM·그래프를 한 번 만든다.

    Returns:
        라우트가 쓸 협력 객체 묶음.

    Raises:
        Exception: 설정·DB·Qdrant·모델 준비에 실패하면 그대로 올린다(앱이 시작되지 않는다).
    """
    settings = Settings.from_env()
    database = Database(settings)
    _check_database(database)
    searcher = QdrantSearcher(QdrantClient(url=settings.qdrant_url))
    searcher.check_ready()
    prompts = PromptBuilder()
    embedder = QueryEmbedder()
    # 첫 요청이 모델 로드를 떠안지 않도록, 모델 로드 실패가 시작 실패로 드러나도록 미리 한 번 부른다.
    embedder.embed("warmup")
    retriever = NoticeRetriever(embedder, searcher, NoticeGrouper(), prompts)
    graph = build_graph(
        settings, retriever, create_chat_model(settings), prompts, create_checkpointer()
    )
    return Services(
        graph=graph,
        repository=NoticeRepository(database, searcher),
        llm_provider=settings.llm_provider,
        database=database,
        searcher=searcher,
    )


def create_app(services: Services | None = None) -> FastAPI:
    """FastAPI 앱을 만든다.

    Args:
        services: 주어지면 그대로 쓴다(테스트용). `None`이면 시작할 때
            `build_services()`로 한 번 만든다.

    Returns:
        `/docs`, `/redoc`이 켜진 앱.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """시작할 때 협력 객체를 만들고, 끝날 때 DB와 Qdrant 연결을 닫는다. 실패하면 시작되지 않는다."""
        if services is None:
            try:
                app.state.services = build_services()
            except Exception:
                _logger.exception("서버 시작 준비 실패")
                raise
        try:
            yield
        finally:
            for resource in (app.state.services.database, app.state.services.searcher):
                if resource is not None:
                    resource.close()

    app = FastAPI(title="rag_service", lifespan=lifespan)
    if services is not None:
        app.state.services = services
    app.include_router(create_router(lambda: app.state.services))
    return app


app = create_app()


def main() -> int:
    """앱을 127.0.0.1:8000에서 실행한다."""
    uvicorn.run(app, host="127.0.0.1", port=8000)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
