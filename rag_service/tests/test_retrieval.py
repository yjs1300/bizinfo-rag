"""NoticeRetriever 테스트."""

import pytest

from rag_service.embedder import QueryEmbedder
from rag_service.grouping import NoticeGrouper
from rag_service.prompts import PromptBuilder
from rag_service.retrieval import NoticeRetriever
from rag_service.search.base import ChunkHit, ChunkSearcher


class FakeEmbedder(QueryEmbedder):
    """고정 벡터를 돌려주는 가짜 임베더."""

    def embed(self, text: str) -> list[float]:
        """고정 벡터를 돌려준다."""
        return [0.1, 0.2]


class FakeSearcher(ChunkSearcher):
    """고정 결과를 돌려주고 호출 인자를 기록하는 가짜 검색기."""

    def __init__(self, hits: list[ChunkHit]) -> None:
        """돌려줄 결과를 받는다."""
        self.hits = hits
        self.calls: list[tuple[list[float], int]] = []

    def search(self, vector: list[float], limit: int) -> list[ChunkHit]:
        """호출 인자를 기록하고 고정 결과를 돌려준다."""
        self.calls.append((vector, limit))
        return self.hits


def test_retrieve_with_fakes() -> None:
    """검색은 top_k=20으로 불리고 근거 글은 [1]로 시작한다."""
    hit = ChunkHit(
        chunk_id="c1",
        announcement_id="A",
        title="공고 A",
        organization=None,
        category=None,
        apply_start=None,
        apply_end=None,
        source_url=None,
        section_title="개요",
        page_no=1,
        content="내용",
        distance=0.2,
    )
    searcher = FakeSearcher([hit])
    retriever = NoticeRetriever(
        FakeEmbedder(), searcher, NoticeGrouper(), PromptBuilder(), top_k=20
    )

    result = retriever.retrieve("질문", {})

    assert searcher.calls == [([0.1, 0.2], 20)]
    assert result.evidence_text.startswith("[1]")
    assert result.grouping.numbering == {"A": 1}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
