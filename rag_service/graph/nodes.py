"""그래프 노드와 응답 정리 함수."""

import re
from datetime import date

from rag_service.grouping import NoticeGroup
from rag_service.schemas import AskResponse, Citation, NoticeCard

NO_EVIDENCE = "NO_EVIDENCE"
SOON_DAYS = 7
_SNIPPET_LENGTH = 120
_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_LINE_PREFIX = "- "


def split_answer(text: str) -> tuple[str, list[str]]:
    """답변 글을 요약 한 줄과 목록 줄로 나눈다.

    Args:
        text: LLM 답변 글.

    Returns:
        (answer, answer_lines). `"- "` 줄이 없으면 글 전체가 answer이고
        answer_lines는 빈 목록이다.
    """
    stripped = text.strip()
    lines = stripped.splitlines()
    bullets = [
        line.strip()[len(_LINE_PREFIX):]
        for line in lines
        if line.strip().startswith(_LINE_PREFIX)
    ]
    if not bullets:
        return stripped, []
    return lines[0].strip(), bullets


def notice_status(apply_end: date | None, today: date) -> tuple[str, str | None]:
    """마감일로 공고 상태와 D-day 글을 정한다.

    Args:
        apply_end: 신청 마감일. 없으면 `None`.
        today: 오늘 날짜.

    Returns:
        (status, d_day). 남은 날이 7 이하면 `soon`, 아니면 `open`.
        마감일이 없으면 `("open", None)`.
    """
    if apply_end is None:
        return "open", None
    remaining = (apply_end - today).days
    status = "soon" if remaining <= SOON_DAYS else "open"
    return status, f"D-{remaining}"


def assemble_response(
    answer_text: str,
    evidence: list[NoticeGroup],
    related: list[NoticeGroup],
    searched: bool,
    today: date,
    latency_ms: int,
) -> AskResponse:
    """LLM 답변과 검색 결과로 API 응답을 만든다.

    Args:
        answer_text: LLM 답변 글.
        evidence: 번호가 있는 근거 공고.
        related: 관련 공고 전체.
        searched: 검색 툴을 한 번이라도 실행했는지 여부.
        today: 오늘 날짜(마감 상태 계산용).
        latency_ms: 응답 시간(ms).

    Returns:
        `no_answer`(검색 안 함 또는 `NO_EVIDENCE`) 또는 `rag` 응답.
    """
    if not searched or answer_text.strip() == NO_EVIDENCE:
        return AskResponse(
            answer_type="no_answer",
            answer="관련 근거를 찾지 못했습니다.",
            answer_lines=[],
            citations=[],
            notices=[],
            latency_ms=latency_ms,
            error_message=None,
        )

    evidence_numbers = {group.n for group in evidence}
    cited = {
        int(number)
        for number in _CITATION_PATTERN.findall(answer_text)
        if int(number) in evidence_numbers
    }
    # 번호가 하나도 남지 않으면 근거 공고 전체를 출처로 본다.
    cited = cited or evidence_numbers

    answer, answer_lines = split_answer(answer_text)
    return AskResponse(
        answer_type="rag",
        answer=answer,
        answer_lines=answer_lines,
        citations=_build_citations([g for g in evidence if g.n in cited]),
        notices=[_build_card(group, cited, today) for group in related],
        latency_ms=latency_ms,
        error_message=None,
    )


def _build_citations(groups: list[NoticeGroup]) -> list[Citation]:
    """출처 공고의 청크마다 Citation 하나를 만든다."""
    return [
        Citation(
            n=group.n,
            announcement_id=group.announcement_id,
            chunk_id=hit.chunk_id,
            title=group.title,
            agency=group.organization,
            field=hit.section_title,
            snippet=hit.content[:_SNIPPET_LENGTH],
            page_no=hit.page_no,
        )
        for group in groups
        for hit in group.hits
    ]


def _build_card(group: NoticeGroup, cited: set[int], today: date) -> NoticeCard:
    """관련 공고 한 건의 카드를 만든다. 출처로 쓴 공고에는 `cited_n`을 붙인다."""
    status, d_day = notice_status(group.apply_end, today)
    return NoticeCard(
        announcement_id=group.announcement_id,
        title=group.title,
        agency=group.organization,
        category=group.category,
        status=status,
        d_day=d_day,
        apply_end=group.apply_end.isoformat() if group.apply_end else None,
        cited_n=group.n if group.n in cited else None,
    )
