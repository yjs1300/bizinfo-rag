"""검색 결과를 공고별로 묶는 모듈."""

from dataclasses import dataclass, replace
from datetime import date

from rag_service.search.base import ChunkHit


@dataclass
class NoticeGroup:
    """한 공고에 속한 검색 결과 묶음.

    Attributes:
        n: 근거 번호. 근거로 쓰지 않는 공고는 `None`.
        announcement_id: 공고 ID.
        title: 공고명.
        organization: 기관.
        category: 분야.
        source_url: 원문 URL.
        apply_start: 신청 시작일.
        apply_end: 신청 마감일.
        hits: 이 공고의 청크(거리 오름차순).
        best_distance: 청크 중 가장 가까운 거리.
    """

    n: int | None
    announcement_id: str
    title: str
    organization: str | None
    category: str | None
    source_url: str | None
    apply_start: date | None
    apply_end: date | None
    hits: list[ChunkHit]
    best_distance: float


@dataclass
class GroupingResult:
    """묶기 결과.

    Attributes:
        evidence: 번호가 있는 근거 공고(공고당 청크 수 제한).
        related: Top N 안의 공고 전부(거리순). 근거 공고에는 `n`이 있다.
        numbering: 이번 호출까지 반영한 공고 ID별 번호.
    """

    evidence: list[NoticeGroup]
    related: list[NoticeGroup]
    numbering: dict[str, int]


class NoticeGrouper:
    """청크 검색 결과를 공고 단위로 묶고 근거 번호를 매기는 객체."""

    def __init__(self, max_notices: int = 3, max_chunks: int = 2) -> None:
        """NoticeGrouper를 만든다.

        Args:
            max_notices: 근거로 쓸 공고 수.
            max_chunks: 근거 공고당 청크 수.
        """
        self._max_notices = max_notices
        self._max_chunks = max_chunks

    def group(self, hits: list[ChunkHit], numbering: dict[str, int]) -> GroupingResult:
        """청크를 공고별로 묶어 순위를 매기고 근거 공고에 번호를 붙인다.

        Args:
            hits: 검색된 청크.
            numbering: 이미 번호를 받은 공고 ID별 번호. 바꾸지 않는다.

        Returns:
            근거 공고, 관련 공고, 갱신된 번호 사전.
        """
        by_notice: dict[str, list[ChunkHit]] = {}
        for hit in sorted(hits, key=lambda h: h.distance):
            by_notice.setdefault(hit.announcement_id, []).append(hit)

        # 사전은 거리순으로 채워지므로 삽입 순서가 곧 공고 순위다.
        ranked = [self._build_group(group_hits) for group_hits in by_notice.values()]

        new_numbering = dict(numbering)
        evidence: list[NoticeGroup] = []
        for group in ranked[: self._max_notices]:
            if group.announcement_id not in new_numbering:
                next_number = max(new_numbering.values(), default=0) + 1
                new_numbering[group.announcement_id] = next_number
            number = new_numbering[group.announcement_id]
            evidence.append(
                replace(group, n=number, hits=group.hits[: self._max_chunks])
            )

        evidence_numbers = {g.announcement_id: g.n for g in evidence}
        related = [
            replace(group, n=evidence_numbers.get(group.announcement_id))
            for group in ranked
        ]
        return GroupingResult(evidence=evidence, related=related, numbering=new_numbering)

    @staticmethod
    def _build_group(hits: list[ChunkHit]) -> NoticeGroup:
        """한 공고의 청크(거리순)로 번호 없는 묶음을 만든다."""
        first = hits[0]
        return NoticeGroup(
            n=None,
            announcement_id=first.announcement_id,
            title=first.title,
            organization=first.organization,
            category=first.category,
            source_url=first.source_url,
            apply_start=first.apply_start,
            apply_end=first.apply_end,
            hits=list(hits),
            best_distance=first.distance,
        )
