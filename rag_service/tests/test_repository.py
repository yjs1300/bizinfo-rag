"""NoticeRepository 테스트. 로컬 MariaDB와 적재된 Qdrant가 필요하다."""

from datetime import date, timedelta

import pytest
from qdrant_client import QdrantClient

from rag_service.database import Database
from rag_service.repository import NoticeRepository
from rag_service.search.qdrant import QdrantSearcher, make_point_id
from rag_service.settings import Settings

TODAY = date(2026, 12, 12)


@pytest.fixture(scope="module")
def database() -> Database:
    """실제 설정으로 만든 DB 객체."""
    return Database(Settings.from_env())


@pytest.fixture(scope="module")
def repository(database: Database) -> NoticeRepository:
    """실제 DB와 Qdrant를 쓰는 저장소."""
    client = QdrantClient(url=Settings.from_env().qdrant_url)
    return NoticeRepository(database, QdrantSearcher(client))


def _pick(database: Database, sql: str) -> dict:
    """예시 행 하나를 SQL로 고른다."""
    with database.connect() as connection, connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchone()


_ATTACHMENT_SQL = (
    "SELECT c.chunk_id, c.announcement_id, c.document_id, c.seq FROM document_chunks c"
    " WHERE c.source_type = 'attachment' AND c.seq >= 1 AND EXISTS ("
    "SELECT 1 FROM document_chunks p WHERE p.document_id = c.document_id AND p.seq = c.seq - 1)"
    " AND EXISTS (SELECT 1 FROM document_chunks n WHERE n.document_id = c.document_id"
    " AND n.seq = c.seq + 1) LIMIT 1"
)
_SUMMARY_SQL = (
    "SELECT chunk_id, announcement_id FROM document_chunks"
    " WHERE source_type = 'api_summary' LIMIT 1"
)


@pytest.mark.db
def test_notice_with_neighbors(database: Database, repository: NoticeRepository) -> None:
    """첨부 청크는 seq-1, seq, seq+1이 순서대로 오고 가운데만 근거다."""
    row = _pick(database, _ATTACHMENT_SQL)

    notice = repository.get_notice(
        row["announcement_id"], [row["chunk_id"]], TODAY
    )

    assert notice is not None
    seqs = [chunk.seq for chunk in notice.body]
    assert seqs == [row["seq"] - 1, row["seq"], row["seq"] + 1]
    assert [chunk.is_evidence for chunk in notice.body] == [False, True, False]
    assert notice.body[1].chunk_id == row["chunk_id"]


@pytest.mark.db
def test_notice_summary_chunk(database: Database, repository: NoticeRepository) -> None:
    """사업개요 청크는 앞뒤 없이 그 청크만 돌려준다."""
    row = _pick(database, _SUMMARY_SQL)

    notice = repository.get_notice(
        row["announcement_id"], [row["chunk_id"]], TODAY
    )

    assert notice is not None
    assert [chunk.chunk_id for chunk in notice.body] == [row["chunk_id"]]
    assert notice.body[0].is_evidence is True


@pytest.mark.db
def test_notice_upcoming_before_start(
    database: Database, repository: NoticeRepository
) -> None:
    """시작 전날은 upcoming이고 시작 당일부터는 아니다."""
    row = _pick(
        database,
        "SELECT announcement_id, apply_start FROM announcements"
        " WHERE apply_start IS NOT NULL LIMIT 1",
    )
    notice_id, start = row["announcement_id"], row["apply_start"]

    before = repository.get_notice(notice_id, [], start - timedelta(days=1))
    opened = repository.get_notice(notice_id, [], start)

    assert before is not None and opened is not None
    assert before.status == "upcoming"
    assert opened.status in {"open", "soon"}


@pytest.mark.db
def test_notice_missing(repository: NoticeRepository) -> None:
    """없는 공고는 None."""
    assert repository.get_notice("NO_SUCH_ID", [], TODAY) is None


@pytest.mark.db
def test_lineage_attachment(database: Database, repository: NoticeRepository) -> None:
    """첨부 청크의 계보는 Qdrant 포인트와 documents가 모두 같은 청크를 가리킨다."""
    row = _pick(database, _ATTACHMENT_SQL)

    lineage = repository.get_lineage(row["chunk_id"])

    assert lineage is not None
    assert lineage.qdrant is not None
    assert lineage.qdrant["point_id"] == make_point_id(row["chunk_id"])
    assert lineage.qdrant["payload"]["document_id"] == row["document_id"]
    assert lineage.rdb.documents is not None
    assert lineage.rdb.documents["document_id"] == row["document_id"]
    assert lineage.announcement["announcement_id"] == row["announcement_id"]


@pytest.mark.db
def test_lineage_summary_chunk(database: Database, repository: NoticeRepository) -> None:
    """사업개요 청크의 계보는 documents가 None이다."""
    row = _pick(database, _SUMMARY_SQL)

    lineage = repository.get_lineage(row["chunk_id"])

    assert lineage is not None
    assert lineage.rdb.documents is None


@pytest.mark.db
def test_lineage_missing(repository: NoticeRepository) -> None:
    """없는 청크는 None."""
    assert repository.get_lineage("NO_SUCH_CHUNK") is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
