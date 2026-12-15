"""MariaDB의 청크와 벡터를 Qdrant에 적재하는 스크립트 (설계 개요 3.4.1).

실행 (저장소 루트): PYTHONPATH=data_pipeline uv run python -m rag_service.index_qdrant

RDB가 원본이다. 실행할 때마다 전체를 덮어쓰고 RDB에서 사라진 청크는 지우므로
여러 번 실행해도 결과가 같다. 벡터는 다시 만들지 않고 `chunk_embeddings`에서 옮긴다.
"""

import numpy as np
from embedding import DIMENSION, MODEL_NAME
from qdrant_client import QdrantClient, models

from rag_service.database import Database
from rag_service.search.qdrant import COLLECTION_NAME, make_point_id
from rag_service.settings import Settings

_BATCH_SIZE = 256
_SCROLL_SIZE = 1000
_TIMEOUT_SECONDS = 60

_STALE_SQL = """
SELECT COUNT(*) AS stale
FROM document_chunks c
LEFT JOIN chunk_embeddings e ON e.chunk_id = c.chunk_id
WHERE e.chunk_id IS NULL OR e.embedded_hash <> c.content_hash OR e.model <> %s
"""

_CHUNK_SQL = """
SELECT c.chunk_id, c.document_id, c.announcement_id, a.is_active,
       a.apply_start, a.apply_end, a.title, a.organization, a.category, a.source_url,
       c.section_title, c.page_no, c.content, e.embedding
FROM document_chunks c
JOIN chunk_embeddings e ON e.chunk_id = c.chunk_id
JOIN announcements a    ON a.announcement_id = c.announcement_id
"""


class ChunkReader:
    """MariaDB에서 적재할 청크를 읽어 Qdrant 포인트로 바꾸는 객체."""

    def __init__(self, database: Database) -> None:
        """ChunkReader를 만든다.

        Args:
            database: DB 연결 객체.
        """
        self._database = database

    def read_points(self) -> list[models.PointStruct]:
        """모든 청크를 벡터와 함께 읽는다.

        Returns:
            청크마다 하나인 포인트 목록.

        Raises:
            RuntimeError: 벡터가 없거나 오래된 청크가 있을 때, 또는 청크가 없을 때.
        """
        with self._database.connect() as connection, connection.cursor() as cursor:
            cursor.execute(_STALE_SQL, (MODEL_NAME,))
            stale = cursor.fetchone()["stale"]
            if stale:
                raise RuntimeError(
                    f"벡터가 없거나 오래된 청크가 {stale}건 있다. "
                    "먼저 data_pipeline/embed_chunks.py를 실행한다"
                )
            cursor.execute(_CHUNK_SQL)
            rows = cursor.fetchall()
        if not rows:
            raise RuntimeError("적재할 청크가 없다. DB 덤프를 복원했는지 확인한다")
        return [to_point(row) for row in rows]


class ChunkIndexer:
    """포인트를 Qdrant 컬렉션에 맞춰 넣는 객체."""

    def __init__(self, client: QdrantClient) -> None:
        """ChunkIndexer를 만든다.

        Args:
            client: Qdrant 클라이언트.
        """
        self._client = client

    def sync(self, points: list[models.PointStruct]) -> int:
        """컬렉션 내용을 주어진 포인트와 같게 만든다.

        Args:
            points: 컬렉션에 있어야 할 포인트 전부.

        Returns:
            RDB에 없어서 지운 포인트 수.

        Raises:
            RuntimeError: 적재 후 건수가 맞지 않을 때.
        """
        self._prepare_collection()
        for start in range(0, len(points), _BATCH_SIZE):
            self._client.upsert(
                COLLECTION_NAME, points=points[start : start + _BATCH_SIZE], wait=True
            )
        removed = self._remove_missing({str(point.id) for point in points})

        stored = self._client.count(COLLECTION_NAME, exact=True).count
        if stored != len(points):
            raise RuntimeError(f"적재 건수가 다르다: RDB {len(points)}, Qdrant {stored}")
        return removed

    def _prepare_collection(self) -> None:
        """컬렉션이 없으면 만들고 필터용 payload 인덱스를 맞춘다.

        HNSW가 필터를 고려해 만들어지도록 데이터를 넣기 전에 인덱스를 먼저 만든다.
        이미 있는 인덱스는 다시 만들어도 그대로다.
        """
        if not self._client.collection_exists(COLLECTION_NAME):
            self._client.create_collection(
                COLLECTION_NAME,
                vectors_config=models.VectorParams(
                    size=DIMENSION, distance=models.Distance.COSINE
                ),
            )
        for field, schema in (
            ("is_active", models.PayloadSchemaType.BOOL),
            ("apply_end", models.PayloadSchemaType.DATETIME),
        ):
            self._client.create_payload_index(
                COLLECTION_NAME, field_name=field, field_schema=schema, wait=True
            )

    def _remove_missing(self, expected_ids: set[str]) -> int:
        """expected_ids에 없는 포인트를 지우고 그 수를 돌려준다."""
        missing: list[str] = []
        offset = None
        while True:
            records, offset = self._client.scroll(
                COLLECTION_NAME,
                limit=_SCROLL_SIZE,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
            missing += [str(r.id) for r in records if str(r.id) not in expected_ids]
            if offset is None:
                break
        if missing:
            self._client.delete(COLLECTION_NAME, points_selector=missing, wait=True)
        return len(missing)


def to_point(row: dict) -> models.PointStruct:
    """DB 행 하나를 Qdrant 포인트로 바꾼다.

    Args:
        row: `_CHUNK_SQL`의 결과 행. `embedding`은 float32 리틀 엔디언 바이트다.

    Returns:
        벡터와 payload를 담은 포인트.
    """
    payload = {key: value for key, value in row.items() if key != "embedding"}
    payload["is_active"] = bool(row["is_active"])
    for field in ("apply_start", "apply_end"):
        payload[field] = row[field].isoformat() if row[field] else None
    return models.PointStruct(
        id=make_point_id(row["chunk_id"]),
        vector=np.frombuffer(row["embedding"], dtype="<f4").tolist(),
        payload=payload,
    )


def main() -> int:
    """설정대로 RDB를 읽어 Qdrant에 적재하고 결과를 출력한다."""
    settings = Settings.from_env()
    database = Database(settings)
    client = QdrantClient(url=settings.qdrant_url, timeout=_TIMEOUT_SECONDS)
    try:
        points = ChunkReader(database).read_points()
        removed = ChunkIndexer(client).sync(points)
    finally:
        client.close()
        database.close()
    print(f"{COLLECTION_NAME}: 적재 {len(points)}건, 삭제 {removed}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
