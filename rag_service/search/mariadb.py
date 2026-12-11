"""MariaDB 벡터 검색 구현."""

from embedding import to_vector_text

from rag_service.clock import today
from rag_service.database import Database
from rag_service.search.base import ChunkHit, ChunkSearcher
from rag_service.settings import Settings

_SEARCH_SQL = """
SELECT c.chunk_id, c.announcement_id, a.title, a.organization, a.category,
       a.apply_end, a.source_url, c.section_title, c.page_no, c.content,
       VEC_DISTANCE_COSINE(e.embedding, VEC_FromText(%s)) AS dist
FROM chunk_embeddings e
JOIN document_chunks c ON c.chunk_id = e.chunk_id
JOIN announcements a   ON a.announcement_id = c.announcement_id
WHERE a.is_active = 1
  AND (a.apply_end IS NULL OR a.apply_end >= %s)
ORDER BY dist
LIMIT %s
"""


class MariaDBSearcher(ChunkSearcher):
    """MariaDB의 `VEC_DISTANCE_COSINE`으로 청크를 찾는 검색기."""

    def __init__(self, database: Database) -> None:
        """MariaDBSearcher를 만든다.

        Args:
            database: 연결을 여는 객체.
        """
        self._database = database

    def search(self, vector: list[float], limit: int) -> list[ChunkHit]:
        """진행 중이고 마감일이 지나지 않은 공고의 청크를 거리 오름차순으로 찾는다.

        마감일은 DB 서버 시간대에 흔들리지 않도록 앱의 오늘 날짜로 비교한다.

        Args:
            vector: 질문 임베딩.
            limit: 돌려줄 최대 개수.

        Returns:
            거리 오름차순의 `ChunkHit` 목록.
        """
        with self._database.connect() as connection, connection.cursor() as cursor:
            cursor.execute(_SEARCH_SQL, (to_vector_text(vector), today(), limit))
            rows = cursor.fetchall()
        return [
            ChunkHit(
                chunk_id=row["chunk_id"],
                announcement_id=row["announcement_id"],
                title=row["title"],
                organization=row["organization"],
                category=row["category"],
                apply_end=row["apply_end"],
                source_url=row["source_url"],
                section_title=row["section_title"],
                page_no=row["page_no"],
                content=row["content"],
                distance=float(row["dist"]),
            )
            for row in rows
        ]


def create_searcher(settings: Settings, database: Database) -> ChunkSearcher:
    """설정에 맞는 검색기를 만든다. 지금은 MariaDB 검색기만 있다.

    Args:
        settings: 실행 설정.
        database: DB 연결 객체.

    Returns:
        검색기.
    """
    return MariaDBSearcher(database)
