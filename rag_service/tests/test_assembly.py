"""응답 정리 함수 테스트."""

from datetime import date, timedelta

import pytest

from rag_service.graph.nodes import (
    NO_ANSWER_TEXT,
    assemble_response,
    notice_status,
    split_answer,
)
from rag_service.grouping import NoticeGroup
from rag_service.search.base import ChunkHit

TODAY = date(2026, 12, 12)


def make_group(
    n: int | None, apply_end: date | None = None, apply_start: date | None = None
) -> NoticeGroup:
    """번호 n의 공고 묶음(청크 2개)을 만든다."""
    hits = [
        ChunkHit(
            chunk_id=f"c{n}-{i}",
            announcement_id=f"A{n}",
            title=f"공고 {n}",
            organization="기관",
            category="분야",
            apply_start=apply_start,
            apply_end=apply_end,
            source_url=None,
            section_title=f"섹션{i}",
            page_no=i,
            content="가" * 200,
            distance=0.1 * i,
        )
        for i in (1, 2)
    ]
    return NoticeGroup(
        n=n,
        announcement_id=f"A{n}",
        title=f"공고 {n}",
        organization="기관",
        category="분야",
        source_url=None,
        apply_start=apply_start,
        apply_end=apply_end,
        hits=hits,
        best_distance=0.1,
    )


def test_split_answer_lines() -> None:
    """첫 줄은 answer, '- ' 줄은 answer_lines(접두어 제거)."""
    answer, lines = split_answer("관련 공고는 2건입니다.\n- A: 내용 [1]\n- B: 내용 [2]")
    assert answer == "관련 공고는 2건입니다."
    assert lines == ["A: 내용 [1]", "B: 내용 [2]"]


def test_split_answer_keeps_plain_lines() -> None:
    """요약 줄과 끝 안내 줄이 모두 answer에 남고 bullet은 answer에 없다."""
    answer, lines = split_answer(
        "요약입니다.\n- A: 내용 [1]\n- B: 내용 [2]\n최종 자격은 원문에서 확인하세요."
    )
    assert answer == "요약입니다.\n최종 자격은 원문에서 확인하세요."
    assert lines == ["A: 내용 [1]", "B: 내용 [2]"]


def test_split_answer_first_line_bullet() -> None:
    """첫 줄이 bullet이어도 answer에 중복되지 않는다."""
    answer, lines = split_answer("- A: 내용 [1]\n안내 줄")
    assert answer == "안내 줄"
    assert lines == ["A: 내용 [1]"]


def test_split_answer_broken_format() -> None:
    """'- ' 줄이 없으면 전체가 answer, answer_lines는 빈 목록."""
    answer, lines = split_answer("한 줄\n두 줄")
    assert answer == "한 줄\n두 줄"
    assert lines == []


def test_status_soon_and_open() -> None:
    """남은 날 7 이하는 soon, 초과는 open, 당일은 D-0."""
    assert notice_status(None, TODAY + timedelta(days=3), TODAY) == ("soon", "D-3")
    assert notice_status(None, TODAY + timedelta(days=10), TODAY) == ("open", "D-10")
    assert notice_status(None, TODAY, TODAY) == ("soon", "D-0")


def test_status_no_deadline() -> None:
    """마감일이 없으면 open, d_day는 None."""
    assert notice_status(None, None, TODAY) == ("open", None)


def test_status_upcoming_before_start() -> None:
    """시작일이 오늘보다 뒤면 마감 7일 이내여도 upcoming이고 d_day는 None."""
    tomorrow = TODAY + timedelta(days=1)
    assert notice_status(tomorrow, TODAY + timedelta(days=30), TODAY) == ("upcoming", None)
    assert notice_status(tomorrow, TODAY + timedelta(days=3), TODAY) == ("upcoming", None)
    assert notice_status(tomorrow, None, TODAY) == ("upcoming", None)


def test_status_opens_on_start_day() -> None:
    """시작 당일부터는 마감일로 상태를 정한다."""
    assert notice_status(TODAY, TODAY + timedelta(days=10), TODAY) == ("open", "D-10")
    assert notice_status(TODAY, TODAY + timedelta(days=3), TODAY) == ("soon", "D-3")


def test_no_evidence_marker() -> None:
    """NO_EVIDENCE(공백 무시)는 no_answer, 출처·목록 없음."""
    groups = [make_group(1)]
    response = assemble_response(" NO_EVIDENCE\n", groups, groups, True, TODAY, 0)
    assert response.answer_type == "no_answer"
    assert response.answer == NO_ANSWER_TEXT
    assert response.citations == []
    assert response.notices == []


@pytest.mark.parametrize("text", ["NO_EVIDENCE.", "  NO_EVIDENCE: 근거 없음\n"])
def test_no_evidence_marker_variants(text: str) -> None:
    """NO_EVIDENCE로 시작하면(뒤에 문장부호가 붙어도) no_answer."""
    groups = [make_group(1)]
    response = assemble_response(text, groups, groups, True, TODAY, 0)
    assert response.answer_type == "no_answer"


def test_searched_but_no_evidence_is_no_answer() -> None:
    """검색은 했지만 근거 공고가 0건이면 no_answer."""
    response = assemble_response("답 [1]", [], [], True, TODAY, 0)
    assert response.answer_type == "no_answer"
    assert response.citations == []
    assert response.notices == []


def test_no_answer_text_wording() -> None:
    """근거 없음 문구는 설계서 문구와 정확히 같다."""
    assert NO_ANSWER_TEXT == (
        "보유한 공고에서 근거를 찾지 못했습니다. 공고에 없는 내용은 답변하지 않습니다."
    )


def test_not_searched() -> None:
    """툴을 부르지 않았으면 no_answer."""
    groups = [make_group(1)]
    response = assemble_response("답 [1]", groups, groups, False, TODAY, 0)
    assert response.answer_type == "no_answer"
    assert response.answer == NO_ANSWER_TEXT
    assert response.citations == []
    assert response.notices == []


def test_cited_numbers_only() -> None:
    """답의 [2]만 출처가 되고 해당 카드에 cited_n이 붙는다."""
    groups = [make_group(1), make_group(2), make_group(3)]
    response = assemble_response("요약\n- 내용 [2]", groups, groups, True, TODAY, 5)
    assert response.answer_type == "rag"
    assert [c.n for c in response.citations] == [2]
    assert response.citations[0].chunk_id == "c2-1"
    assert response.citations[0].field == "섹션1"
    assert len(response.citations[0].snippet) == 120
    assert response.latency_ms == 5
    assert [c.cited_n for c in response.notices] == [None, 2, None]


def test_unknown_number_falls_back() -> None:
    """근거에 없는 [9]만 있으면 근거 공고 전체가 출처."""
    groups = [make_group(1), make_group(2), make_group(3)]
    response = assemble_response("답 [9]", groups, groups, True, TODAY, 0)
    assert [c.n for c in response.citations] == [1, 2, 3]
    assert [c.cited_n for c in response.notices] == [1, 2, 3]


def test_notice_card_status_and_dates() -> None:
    """카드에 status, d_day, apply_end(ISO)가 채워진다."""
    group = make_group(1, TODAY + timedelta(days=2))
    response = assemble_response("답 [1]", [group], [group], True, TODAY, 0)
    card = response.notices[0]
    assert (card.status, card.d_day) == ("soon", "D-2")
    assert card.apply_end == (TODAY + timedelta(days=2)).isoformat()


def test_notice_card_upcoming() -> None:
    """접수 전 공고 카드는 upcoming이고 시작일(ISO)이 채워진다."""
    start, end = TODAY + timedelta(days=2), TODAY + timedelta(days=5)
    group = make_group(1, end, start)
    response = assemble_response("답 [1]", [group], [group], True, TODAY, 0)
    card = response.notices[0]
    assert (card.status, card.d_day) == ("upcoming", None)
    assert (card.apply_start, card.apply_end) == (start.isoformat(), end.isoformat())


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
