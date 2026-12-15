"""공고 상세·계보 조회 모듈 (설계서 8장). 읽기만 한다."""

from datetime import date

from pymysql.cursors import DictCursor

from rag_service.database import Database
from rag_service.graph.nodes import notice_status
from rag_service.schemas import BodyChunk, LineageResponse, LineageRows, NoticeDetail
from rag_service.search.qdrant import QdrantSearcher


class NoticeRepository:
    """공고 상세는 MariaDB에서, 계보는 Qdrant와 MariaDB에서 읽는 객체."""

    def __init__(self, database: Database, searcher: QdrantSearcher) -> None:
        """NoticeRepository를 만든다.

        Args:
            database: DB 연결 객체.
            searcher: 계보에서 Qdrant 포인트를 찾을 검색기.
        """
        self._database = database
        self._searcher = searcher

    def get_notice(
        self, announcement_id: str, chunk_ids: list[str], today: date
    ) -> NoticeDetail | None:
        """공고 정보와 근거 청크(앞뒤 1개 포함) 본문을 읽는다.

        Args:
            announcement_id: 공고 ID.
            chunk_ids: 근거 청크 ID 목록.
            today: 상태 계산에 쓸 오늘 날짜.

        Returns:
            공고 상세. 공고가 없으면 `None`.
        """
        with self._database.connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT announcement_id, title, organization, apply_start, apply_end,"
                " target, category, source_url"
                " FROM announcements WHERE announcement_id = %s",
                (announcement_id,),
            )
            notice = cursor.fetchone()
            if notice is None:
                return None
            cursor.execute(
                "SELECT region FROM announcement_regions"
                " WHERE announcement_id = %s ORDER BY region",
                (announcement_id,),
            )
            regions = [row["region"] for row in cursor.fetchall()]
            body = self._read_body(cursor, announcement_id, chunk_ids)

        status, _ = notice_status(notice["apply_start"], notice["apply_end"], today)
        return NoticeDetail(
            announcement_id=notice["announcement_id"],
            title=notice["title"],
            agency=notice["organization"],
            apply_start=_iso(notice["apply_start"]),
            apply_end=_iso(notice["apply_end"]),
            status=status,
            target_text=notice["target"],
            regions=regions,
            category=notice["category"],
            source_url=notice["source_url"],
            body=body,
        )

    def get_lineage(self, chunk_id: str) -> LineageResponse | None:
        """청크의 Qdrant 포인트와 문서, 공고까지의 RDB 원본 행을 읽는다.

        Args:
            chunk_id: 청크 ID.

        Returns:
            계보. 청크가 없으면 `None`. 사업개요 청크는 `documents`가 `None`이고
            Qdrant에 적재되지 않은 청크는 `qdrant`가 `None`이다.
        """
        with self._database.connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT chunk_id, announcement_id, document_id, seq, section_title,"
                " page_no, source_type FROM document_chunks WHERE chunk_id = %s",
                (chunk_id,),
            )
            chunk = cursor.fetchone()
            if chunk is None:
                return None
            document = None
            if chunk["document_id"] is not None:
                cursor.execute(
                    "SELECT document_id, filename, role, format"
                    " FROM documents WHERE document_id = %s",
                    (chunk["document_id"],),
                )
                document = cursor.fetchone()
            cursor.execute(
                "SELECT announcement_id, title, organization, apply_end, is_active"
                " FROM announcements WHERE announcement_id = %s",
                (chunk["announcement_id"],),
            )
            notice = cursor.fetchone()
        if notice is None:
            return None

        notice_row = {**notice, "apply_end": _iso(notice["apply_end"])}
        return LineageResponse(
            announcement={
                "announcement_id": notice["announcement_id"],
                "title": notice["title"],
            },
            qdrant=self._searcher.find_point(chunk_id),
            rdb=LineageRows(
                document_chunks=chunk, documents=document, announcements=notice_row
            ),
        )

    @staticmethod
    def _read_body(
        cursor: DictCursor, announcement_id: str, chunk_ids: list[str]
    ) -> list[BodyChunk]:
        """근거 청크와 같은 문서 안의 앞뒤 1개를 순번대로 모은다."""
        if not chunk_ids:
            return []
        placeholders = ",".join(["%s"] * len(chunk_ids))
        cursor.execute(
            "SELECT chunk_id, document_id, seq, section_title, content"
            f" FROM document_chunks WHERE announcement_id = %s"
            f" AND chunk_id IN ({placeholders})",
            [announcement_id, *chunk_ids],
        )
        evidence = cursor.fetchall()
        evidence_ids = {row["chunk_id"] for row in evidence}

        collected: dict[str, dict] = {}
        for row in evidence:
            if row["document_id"] is None:
                collected[row["chunk_id"]] = row
                continue
            cursor.execute(
                "SELECT chunk_id, document_id, seq, section_title, content"
                " FROM document_chunks"
                " WHERE document_id = %s AND seq BETWEEN %s - 1 AND %s + 1"
                " ORDER BY seq",
                (row["document_id"], row["seq"], row["seq"]),
            )
            for neighbor in cursor.fetchall():
                collected[neighbor["chunk_id"]] = neighbor

        ordered = sorted(
            collected.values(), key=lambda row: (row["document_id"] or "", row["seq"])
        )
        return [
            BodyChunk(
                chunk_id=row["chunk_id"],
                seq=row["seq"],
                section_title=row["section_title"],
                text=row["content"],
                is_evidence=row["chunk_id"] in evidence_ids,
            )
            for row in ordered
        ]


def _iso(value: date | None) -> str | None:
    """날짜를 ISO 문자열로 바꾼다. 없으면 `None`."""
    return value.isoformat() if value is not None else None
