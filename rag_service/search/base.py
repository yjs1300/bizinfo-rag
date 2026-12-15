"""검색 결과 모델과 검색기 계약."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ChunkHit:
    """검색된 청크 한 건과 그 공고 정보.

    Attributes:
        chunk_id: 청크 ID.
        announcement_id: 공고 ID.
        title: 공고명.
        organization: 기관.
        category: 분야.
        apply_start: 신청 시작일. 없으면 `None`.
        apply_end: 신청 마감일. 없으면 `None`.
        source_url: 원문 URL.
        section_title: 섹션 제목.
        page_no: 쪽 번호.
        content: 청크 본문.
        distance: 질문 벡터와의 코사인 거리. 작을수록 가깝다.
    """

    chunk_id: str
    announcement_id: str
    title: str
    organization: str | None
    category: str | None
    apply_start: date | None
    apply_end: date | None
    source_url: str | None
    section_title: str | None
    page_no: int | None
    content: str
    distance: float


class ChunkSearcher(ABC):
    """질문 벡터로 가까운 청크를 찾는 검색기의 공통 계약."""

    @abstractmethod
    def search(self, vector: list[float], limit: int) -> list[ChunkHit]:
        """가까운 청크를 거리 오름차순으로 찾는다.

        Args:
            vector: 질문 임베딩.
            limit: 돌려줄 최대 개수.

        Returns:
            거리 오름차순의 `ChunkHit` 목록.
        """
