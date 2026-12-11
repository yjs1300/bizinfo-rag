"""MariaDBSearcher 테스트. 로컬 MariaDB와 임베딩 모델이 필요하다."""

import pytest
from embedding import embed_query

from rag_service.database import Database
from rag_service.search.mariadb import MariaDBSearcher
from rag_service.settings import Settings


@pytest.mark.db
def test_search_returns_active_hits() -> None:
    """Top 20이 거리 오름차순이고 모두 진행 중 공고이며 1위가 마을기업 공고다."""
    database = Database(Settings.from_env())
    searcher = MariaDBSearcher(database)

    hits = searcher.search(embed_query("마을기업 지정 요건"), 20)

    assert len(hits) == 20
    distances = [hit.distance for hit in hits]
    assert distances == sorted(distances)
    assert "마을기업" in hits[0].title

    ids = sorted({hit.announcement_id for hit in hits})
    placeholders = ",".join(["%s"] * len(ids))
    with database.connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT announcement_id FROM announcements "
            f"WHERE is_active = 1 AND announcement_id IN ({placeholders})",
            ids,
        )
        active = {row["announcement_id"] for row in cursor.fetchall()}
    assert active == set(ids)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
