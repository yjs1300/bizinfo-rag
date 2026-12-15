"""QdrantSearcher와 적재 테스트. `db` 마크가 없는 것은 메모리 Qdrant로 서버 없이 돈다."""

from datetime import date, timedelta

import numpy as np
import pytest
from embedding import DIMENSION, embed_query
from qdrant_client import QdrantClient

from rag_service.clock import today
from rag_service.index_qdrant import ChunkIndexer, to_point
from rag_service.search.qdrant import COLLECTION_NAME, QdrantSearcher, make_point_id
from rag_service.settings import Settings


def make_vector(angle: float) -> np.ndarray:
    """첫 두 축에서 angle만큼 돌린 길이 1의 벡터를 만든다."""
    vector = np.zeros(DIMENSION, dtype="<f4")
    vector[0], vector[1] = np.cos(angle), np.sin(angle)
    return vector


def make_row(
    chunk_id: str,
    angle: float = 0.0,
    apply_end: date | None = None,
    apply_start: date | None = None,
    is_active: int = 1,
) -> dict:
    """적재 SQL 결과와 같은 모양의 행을 만든다."""
    return {
        "chunk_id": chunk_id, "document_id": None, "announcement_id": f"N-{chunk_id}",
        "is_active": is_active, "apply_start": apply_start, "apply_end": apply_end,
        "title": f"공고 {chunk_id}",
        "organization": "기관", "category": None, "source_url": None,
        "section_title": "사업개요", "page_no": None, "content": f"본문 {chunk_id}",
        "embedding": make_vector(angle).tobytes(),
    }


@pytest.fixture
def client() -> QdrantClient:
    """비어 있는 메모리 Qdrant."""
    return QdrantClient(":memory:")


def load(client: QdrantClient, rows: list[dict]) -> int:
    """행들을 적재하고 지운 수를 돌려준다."""
    return ChunkIndexer(client).sync([to_point(row) for row in rows])


def test_search_orders_by_distance_and_fills_hit(client: QdrantClient) -> None:
    """가까운 순서로 오고, 거리는 1 - 코사인이며, payload가 그대로 채워진다."""
    start, end = today() - timedelta(days=3), today() + timedelta(days=3)
    load(client, [
        make_row("far", 1.0), make_row("near", 0.1, end, start), make_row("mid", 0.5)
    ])

    hits = QdrantSearcher(client).search(make_vector(0.0).tolist(), 2)

    assert [hit.chunk_id for hit in hits] == ["near", "mid"]
    assert hits[0].distance == pytest.approx(1 - np.cos(0.1), abs=1e-5)
    assert (hits[0].apply_start, hits[0].apply_end) == (start, end)
    assert hits[0].announcement_id == "N-near"
    assert hits[0].content == "본문 near"
    assert (hits[1].apply_start, hits[1].apply_end) == (None, None)


def test_search_keeps_only_open_notices(client: QdrantClient) -> None:
    """마감일이 지났거나 비활성인 공고만 빠지고, 접수 전 공고는 남는다."""
    load(client, [
        make_row("past", apply_end=today() - timedelta(days=1)),
        make_row("today", apply_end=today()),
        make_row("no_end"),
        make_row(
            "upcoming",
            apply_end=today() + timedelta(days=9),
            apply_start=today() + timedelta(days=2),
        ),
        make_row("inactive", is_active=0),
    ])

    hits = QdrantSearcher(client).search(make_vector(0.0).tolist(), 10)

    assert {hit.chunk_id for hit in hits} == {"today", "no_end", "upcoming"}


def test_sync_is_repeatable_and_removes_missing(client: QdrantClient) -> None:
    """다시 적재해도 건수가 같고, 바뀐 값은 덮어쓰며, 사라진 청크는 지운다."""
    load(client, [make_row("a"), make_row("b")])
    assert load(client, [make_row("a"), make_row("b")]) == 0

    changed = {**make_row("a"), "is_active": 0}
    assert load(client, [changed]) == 1

    assert client.count(COLLECTION_NAME).count == 1
    point = QdrantSearcher(client).find_point("a")
    assert point is not None
    assert point["payload"]["is_active"] is False


def test_find_point_returns_lineage_fields_only(client: QdrantClient) -> None:
    """계보용 payload에는 ID와 섹션만 있고 본문은 없다. 없는 청크는 None."""
    load(client, [make_row("a")])
    searcher = QdrantSearcher(client)

    assert searcher.find_point("a") == {
        "point_id": make_point_id("a"),
        "payload": {
            "announcement_id": "N-a", "document_id": None, "chunk_id": "a",
            "section_title": "사업개요", "is_active": True,
        },
    }
    assert searcher.find_point("missing") is None


def test_check_ready_fails_when_not_loaded(client: QdrantClient) -> None:
    """컬렉션이 없으면 적재 방법을 알려 주며 실패하고, 적재 후에는 통과한다."""
    searcher = QdrantSearcher(client)
    with pytest.raises(RuntimeError, match="index_qdrant"):
        searcher.check_ready()

    load(client, [make_row("a")])
    searcher.check_ready()


@pytest.mark.db
def test_search_on_loaded_collection() -> None:
    """적재된 실제 데이터에서 Top 20이 거리순이고 1위가 마을기업 공고다."""
    searcher = QdrantSearcher(QdrantClient(url=Settings.from_env().qdrant_url))

    hits = searcher.search(embed_query("마을기업 지정 요건"), 20)
    searcher.close()

    assert len(hits) == 20
    distances = [hit.distance for hit in hits]
    assert distances == sorted(distances)
    assert "마을기업" in hits[0].title
    assert all(hit.apply_end is None or hit.apply_end >= today() for hit in hits)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
