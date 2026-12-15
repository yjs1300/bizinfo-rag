"""PromptBuilder 테스트."""

from datetime import date

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from rag_service.grouping import NoticeGroup
from rag_service.prompts import PromptBuilder
from rag_service.search.base import ChunkHit


def _hit(section_title: str | None, page_no: int | None, content: str) -> ChunkHit:
    """테스트용 ChunkHit을 만든다."""
    return ChunkHit(
        chunk_id="c",
        announcement_id="A",
        title="공고명",
        organization=None,
        category=None,
        apply_start=None,
        apply_end=None,
        source_url=None,
        section_title=section_title,
        page_no=page_no,
        content=content,
        distance=0.1,
    )


def _group(
    n: int,
    organization: str | None,
    apply_end: date | None,
    hits: list[ChunkHit],
) -> NoticeGroup:
    """테스트용 NoticeGroup을 만든다."""
    return NoticeGroup(
        n=n,
        announcement_id="A",
        title="공고명",
        organization=organization,
        category=None,
        source_url=None,
        apply_start=None,
        apply_end=apply_end,
        hits=hits,
        best_distance=0.1,
    )


def test_format_evidence() -> None:
    """청크 두 개(쪽 있음/없음)를 정해진 글 형식으로 만든다."""
    group = _group(
        1,
        "기관",
        date(2026, 12, 31),
        [_hit("지원대상", 3, "소상공인"), _hit(None, None, "신청 안내")],
    )
    text = PromptBuilder().format_evidence([group])
    assert text == (
        "[1] 공고명 (기관 · 마감 2026-12-31)\n"
        "  - 지원대상 (3쪽): 소상공인\n"
        "  - 본문: 신청 안내"
    )


def test_format_evidence_without_organization_and_deadline() -> None:
    """기관이 없으면 생략하고, 마감일이 없으면 `마감 없음`이다."""
    group = _group(2, None, None, [_hit("개요", None, "내용")])
    text = PromptBuilder().format_evidence([group])
    assert text == "[2] 공고명 (마감 없음)\n  - 개요: 내용"


def test_format_evidence_multiple_notices() -> None:
    """공고 블록은 빈 줄 없이 이어진다."""
    groups = [
        _group(1, None, None, [_hit("가", 1, "x")]),
        _group(2, None, None, [_hit("나", 2, "y")]),
    ]
    lines = PromptBuilder().format_evidence(groups).split("\n")
    assert lines[0].startswith("[1] ")
    assert lines[2].startswith("[2] ")


def test_system_prompt_has_rules() -> None:
    """시스템 프롬프트에 NO_EVIDENCE 표시와 근거 번호 규칙이 있다."""
    prompt = PromptBuilder().system_prompt()
    assert "NO_EVIDENCE" in prompt
    assert "[n]" in prompt


def test_build_messages_last_is_human() -> None:
    """마지막 메시지는 근거와 질문을 담은 HumanMessage다."""
    history = [HumanMessage("앞 질문"), AIMessage("앞 답")]
    messages = PromptBuilder().build_messages("질문입니다", history, "[1] 근거글")
    assert isinstance(messages[0], SystemMessage)
    assert messages[1:3] == history
    assert isinstance(messages[-1], HumanMessage)
    assert "질문입니다" in messages[-1].content
    assert "[1] 근거글" in messages[-1].content


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
