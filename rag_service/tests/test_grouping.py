"""NoticeGrouper 테스트."""

from dataclasses import replace
from datetime import date

import pytest

from rag_service.grouping import NoticeGrouper
from rag_service.search.base import ChunkHit


def _hit(chunk_id: str, announcement_id: str, distance: float) -> ChunkHit:
    """테스트용 가짜 ChunkHit을 만든다."""
    return ChunkHit(
        chunk_id=chunk_id,
        announcement_id=announcement_id,
        title=f"공고 {announcement_id}",
        organization=None,
        category=None,
        apply_start=None,
        apply_end=None,
        source_url=None,
        section_title=None,
        page_no=None,
        content="본문",
        distance=distance,
    )


def test_rank_by_best_distance() -> None:
    """청크가 많은 공고가 아니라 가장 가까운 청크를 가진 공고가 1위다."""
    hits = [_hit(f"a{i}", "A", 0.30 + i * 0.01) for i in range(5)]
    hits.append(_hit("b0", "B", 0.26))

    result = NoticeGrouper().group(sorted(hits, key=lambda h: h.distance), {})

    assert result.evidence[0].announcement_id == "B"
    assert result.evidence[0].best_distance == 0.26


def test_group_keeps_application_period() -> None:
    """공고 묶음에 청크의 신청 시작일과 마감일이 그대로 담긴다."""
    start, end = date(2026, 12, 17), date(2026, 12, 23)
    hit = replace(_hit("a0", "A", 0.1), apply_start=start, apply_end=end)
    group = NoticeGrouper().group([hit], {}).related[0]
    assert (group.apply_start, group.apply_end) == (start, end)


def test_limits() -> None:
    """근거는 3개 공고, 공고당 2청크, 관련 목록은 5개다."""
    hits = [
        _hit(f"{aid}{i}", aid, 0.1 * (n + 1) + i * 0.01)
        for n, aid in enumerate("ABCDE")
        for i in range(3)
    ]

    result = NoticeGrouper().group(sorted(hits, key=lambda h: h.distance), {})

    assert len(result.evidence) == 3
    assert all(len(group.hits) <= 2 for group in result.evidence)
    assert len(result.related) == 5
    assert [g.n for g in result.evidence] == [1, 2, 3]
    assert all(g.n is None for g in result.related[3:])


def test_numbering_continues() -> None:
    """기존 번호는 유지하고 새 공고는 이어서 번호를 받는다."""
    hits = [_hit("d0", "D", 0.1), _hit("a0", "A", 0.2)]

    result = NoticeGrouper().group(hits, {"A": 1, "B": 2, "C": 3})

    assert result.numbering == {"A": 1, "B": 2, "C": 3, "D": 4}
    assert [(g.announcement_id, g.n) for g in result.evidence] == [("D", 4), ("A", 1)]


def test_input_numbering_unchanged() -> None:
    """입력 numbering 사전은 바뀌지 않는다."""
    numbering = {"A": 1}

    NoticeGrouper().group([_hit("d0", "D", 0.1)], numbering)

    assert numbering == {"A": 1}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
