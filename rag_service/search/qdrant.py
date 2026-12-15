"""Qdrant 벡터 검색 구현과 컬렉션 규칙 (설계 개요 3.4.1)."""

import uuid
from datetime import date

from qdrant_client import QdrantClient, models

from rag_service.clock import today
from rag_service.search.base import ChunkHit, ChunkSearcher

COLLECTION_NAME = "notice_chunks"
_LINEAGE_FIELDS = [
    "announcement_id",
    "document_id",
    "chunk_id",
    "section_title",
    "is_active",
]


def make_point_id(chunk_id: str) -> str:
    """청크 ID로 Qdrant 포인트 ID를 만든다.

    Qdrant ID는 정수나 UUID만 되므로 바꾼다. 같은 청크는 늘 같은 ID가 된다.
    """
    return str(uuid.uuid5(uuid.NAMESPACE_OID, chunk_id))


class QdrantSearcher(ChunkSearcher):
    """Qdrant `notice_chunks` 컬렉션에서 청크를 찾는 검색기."""

    def __init__(self, client: QdrantClient) -> None:
        """QdrantSearcher를 만든다.

        Args:
            client: Qdrant 클라이언트. `close()`가 닫는다.
        """
        self._client = client

    def check_ready(self) -> None:
        """컬렉션이 있고 비어 있지 않은지 확인한다.

        Raises:
            RuntimeError: 컬렉션이 없거나 비어 있을 때.
            Exception: Qdrant에 연결하지 못하면 클라이언트 예외를 그대로 올린다.
        """
        exists = self._client.collection_exists(COLLECTION_NAME)
        if not exists or self._client.count(COLLECTION_NAME).count == 0:
            raise RuntimeError(
                f"Qdrant 컬렉션 {COLLECTION_NAME}이 비어 있다. "
                "먼저 python -m rag_service.index_qdrant로 적재한다"
            )

    def search(self, vector: list[float], limit: int) -> list[ChunkHit]:
        """진행 중이고 마감일이 지나지 않은 공고의 청크를 거리 오름차순으로 찾는다.

        Args:
            vector: 질문 임베딩.
            limit: 돌려줄 최대 개수.

        Returns:
            거리 오름차순의 `ChunkHit` 목록.
        """
        response = self._client.query_points(
            COLLECTION_NAME,
            query=vector,
            query_filter=_open_notice_filter(today()),
            limit=limit,
            with_payload=True,
        )
        return [_to_hit(point) for point in response.points]

    def find_point(self, chunk_id: str) -> dict | None:
        """계보에 보여 줄 포인트 ID와 payload를 읽는다.

        Args:
            chunk_id: 청크 ID.

        Returns:
            `point_id`와 `payload`(본문 제외). 적재되지 않은 청크면 `None`.
        """
        points = self._client.retrieve(
            COLLECTION_NAME,
            ids=[make_point_id(chunk_id)],
            with_payload=_LINEAGE_FIELDS,
        )
        if not points:
            return None
        return {"point_id": str(points[0].id), "payload": points[0].payload}

    def close(self) -> None:
        """Qdrant 연결을 닫는다."""
        self._client.close()


def _open_notice_filter(current: date) -> models.Filter:
    """진행 중이고 마감일이 없거나 오늘 이후인 공고만 남기는 필터를 만든다."""
    return models.Filter(
        must=[
            models.FieldCondition(
                key="is_active", match=models.MatchValue(value=True)
            ),
            models.Filter(
                should=[
                    models.FieldCondition(
                        key="apply_end", range=models.DatetimeRange(gte=current)
                    ),
                    models.IsNullCondition(
                        is_null=models.PayloadField(key="apply_end")
                    ),
                ]
            ),
        ]
    )


def _to_hit(point: models.ScoredPoint) -> ChunkHit:
    """검색된 포인트를 `ChunkHit`로 바꾼다. 코사인 유사도는 거리(1 - 유사도)로 바꾼다."""
    payload = point.payload
    return ChunkHit(
        chunk_id=payload["chunk_id"],
        announcement_id=payload["announcement_id"],
        title=payload["title"],
        organization=payload["organization"],
        category=payload["category"],
        apply_start=_to_date(payload["apply_start"]),
        apply_end=_to_date(payload["apply_end"]),
        source_url=payload["source_url"],
        section_title=payload["section_title"],
        page_no=payload["page_no"],
        content=payload["content"],
        distance=1.0 - point.score,
    )


def _to_date(value: str | None) -> date | None:
    """payload의 ISO 날짜 글을 날짜로 바꾼다. 없으면 `None`."""
    return date.fromisoformat(value) if value else None
