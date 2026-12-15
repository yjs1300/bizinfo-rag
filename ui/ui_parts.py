"""
ui_parts.py  ─ 여러 화면에서 같이 쓰는 '화면 조각'과 디자인(CSS)

- 색상·글꼴 같은 디자인은 CSS 한 곳에 모아 두었습니다.
- 배지(작은 라벨), 공고 상태 표시처럼 반복되는 모양은 함수로 만들어 재사용합니다.
"""

import html
import re

import streamlit as st

# ── 디자인 색상 (설계서의 디자인 시스템과 같음) ──
NAVY = "#1F3A5F"
TEAL = "#0F766E"
GREEN = "#15803D"
AMBER = "#B45309"
GRAY = "#6B7280"

CSS = f"""
<style>
/* 전체 글꼴: Pretendard → 맑은 고딕 순서로 사용 */
html, body, [class*="css"] {{ font-family: 'Pretendard', 'Malgun Gothic', sans-serif; }}
.block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 5rem !important; max-width: 1280px; }}

/* 배지(작은 라벨) */
.badge {{ display:inline-block; padding:2px 10px; border-radius:6px; font-size:12px; font-weight:700; border:1px solid; }}
.badge-rag  {{ color:{NAVY}; border-color:{NAVY}; }}
.badge-sql  {{ color:{TEAL}; border-color:{TEAL}; }}
.badge-none {{ color:{GRAY}; border-color:#9CA3AF; }}

/* 공고 상태 표시 (접수예정/접수중/마감임박/마감) */
.status {{ display:inline-block; padding:1px 8px; border-radius:999px; color:#fff; font-size:12px; }}
.status-upcoming {{ background:{NAVY}; }}
.status-open   {{ background:{GREEN}; }}
.status-soon   {{ background:{AMBER}; }}
.status-closed {{ background:#9CA3AF; }}

/* 출처 번호 [1] [2] */
.cite {{ display:inline-block; background:{NAVY}; color:#fff; border-radius:4px; font-size:11px; padding:0 6px; margin-left:2px; }}

/* 조건 칩 */
.chip {{ display:inline-block; padding:3px 10px; margin:0 4px 4px 0; border-radius:999px; background:#EEF2F7; color:{NAVY}; font-size:13px; }}

/* 공고 카드 안의 작은 글씨 */
.meta {{ color:{GRAY}; font-size:13px; }}
.title {{ font-weight:700; font-size:15px; }}

/* 근거 문단 강조 */
[class*="st-key-evidence_"] {{ background:#FEF3C7; border-radius:6px; padding:8px 10px; }}
.evidence-label {{ color:{AMBER}; font-size:11px; font-weight:700; }}
[class*="st-key-para_"] {{ padding:8px 10px; border-radius:6px; background:#FFFFFF; }}
</style>
"""

STATUS_LABEL = {"upcoming": "접수예정", "open": "접수중", "soon": "마감임박", "closed": "마감"}
TYPE_BADGE = {
    "rag": ("공고 근거 답변", "badge-rag"),
    "sql": ("숫자 답변 (DB에서 직접 조회)", "badge-sql"),
    "no_answer": ("근거 없음", "badge-none"),
}


def apply_css():
    """페이지 맨 위에서 한 번 불러 디자인을 적용합니다."""
    st.markdown(CSS, unsafe_allow_html=True)


EMPTY_TEXT = "정보 없음"
_MARKDOWN_MARKS = re.compile(r"[\\`*_~$\[\]|#]")
_HEADING = re.compile(r"^#{1,6}[ \t]+(.+)$", re.MULTILINE)
_TABLE_RULE = re.compile(r"\|[ \t|:-]*-{3}[ \t|:-]*")


def esc(text: object) -> str:
    """데이터 값을 한 줄 글자로 안전하게 바꿉니다.

    HTML 기호와 마크다운 기호가 화면 모양을 바꾸지 못하게 하고,
    값이 없으면(None, 빈 문자열) "정보 없음"을 돌려줍니다.
    """
    if text is None or not str(text).strip():
        return EMPTY_TEXT
    one_line = html.escape(" ".join(str(text).split()), quote=False)
    return _MARKDOWN_MARKS.sub(lambda mark: f"&#{ord(mark.group())};", one_line)


def snippet(text: str) -> str:
    """출처에 보여 줄 문단 앞부분. 제목(##)과 표(|) 기호를 떼고 한 줄로 만듭니다."""
    without_table = _TABLE_RULE.sub(" ", _HEADING.sub(r"\1", text)).replace("|", " ")
    return esc(without_table)


def body_markdown(text: str) -> str:
    """공고 본문(표·목록이 있는 마크다운)을 패널 크기에 맞게 바꿉니다.

    제목은 굵은 글씨로 낮추고, 기간 표시(~)와 금액($)이 취소선·수식으로
    바뀌지 않게 합니다. HTML은 허용하지 않고 st.markdown 에 그대로 넘깁니다.
    """
    lowered = _HEADING.sub(r"\n**\1**\n", text)
    return lowered.replace("~", r"\~").replace("$", r"\$")


def answer_line(line: str, citations: list[dict]) -> str:
    """답변 한 줄에서 HTML을 막고 [1] 같은 번호를 출처 배지로 바꿉니다."""
    safe = html.escape(line, quote=False).replace("~", r"\~")
    for c in citations:
        safe = safe.replace(f"[{c['n']}]", f"<span class='cite'>{c['n']}</span>")
    return safe


def type_badge(answer_type: str) -> str:
    label, cls = TYPE_BADGE.get(answer_type, ("", "badge-none"))
    return f'<span class="badge {cls}">{label}</span>'


def status_badge(status: str) -> str:
    return f'<span class="status status-{status}">{STATUS_LABEL.get(status, status)}</span>'


def chips(items) -> str:
    return "".join(f'<span class="chip">{esc(i)}</span>' for i in items)


def header(is_mock: bool = True) -> None:
    """화면 위쪽의 서비스 이름. MVP에서는 데이터 기준 시각을 보여 주지 않습니다.

    Args:
        is_mock: 가짜 데이터로 동작 중인지 여부. 참이면 가상 데이터라고 알립니다.
    """
    st.markdown("### 지원사업 찾기 도우미")
    if is_mock:
        st.caption("화면 시안입니다. 공고명·기관·수치는 모두 가상 데이터입니다.")
    else:
        st.caption("기업마당 지원사업 공고를 바탕으로 답합니다. 신청 전에 원문 공고를 꼭 확인해 주세요.")
