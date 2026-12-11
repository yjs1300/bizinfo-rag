"""질문에서 근거 글까지 검색 단계를 묶는 모듈."""

from dataclasses import dataclass

from rag_service.embedder import QueryEmbedder
from rag_service.grouping import GroupingResult, NoticeGrouper
from rag_service.prompts import PromptBuilder
from rag_service.search.base import ChunkSearcher


@dataclass
class Retrieval:
    """검색 결과.

    Attributes:
        evidence_text: 프롬프트나 툴 결과에 넣을 근거 글.
        grouping: 공고별 묶기 결과.
    """

    evidence_text: str
    grouping: GroupingResult


class NoticeRetriever:
    """질문을 임베딩해 검색하고 공고별로 묶어 근거 글을 만드는 객체."""

    def __init__(
        self,
        embedder: QueryEmbedder,
        searcher: ChunkSearcher,
        grouper: NoticeGrouper,
        prompts: PromptBuilder,
        top_k: int = 20,
    ) -> None:
        """NoticeRetriever를 만든다.

        Args:
            embedder: 질문 임베더.
            searcher: 청크 검색기.
            grouper: 공고별 묶기 객체.
            prompts: 근거 글을 만드는 프롬프트 빌더.
            top_k: 검색할 청크 수.
        """
        self._embedder = embedder
        self._searcher = searcher
        self._grouper = grouper
        self._prompts = prompts
        self._top_k = top_k

    def retrieve(self, query: str, numbering: dict[str, int]) -> Retrieval:
        """검색어로 근거를 찾는다.

        Args:
            query: 검색어.
            numbering: 이미 번호를 받은 공고 ID별 번호.

        Returns:
            근거 글과 묶기 결과.
        """
        vector = self._embedder.embed(query)
        hits = self._searcher.search(vector, self._top_k)
        grouping = self._grouper.group(hits, numbering)
        evidence_text = self._prompts.format_evidence(grouping.evidence)
        return Retrieval(evidence_text=evidence_text, grouping=grouping)
