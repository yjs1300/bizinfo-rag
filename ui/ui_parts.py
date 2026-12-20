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
SOFT = "#6D89A8"
TEAL = "#0F766E"
GREEN = "#15803D"
AMBER = "#B45309"
GRAY = "#6B7280"

CSS = f"""
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');

/* 전체 글꼴: Pretendard → 맑은 고딕 순서로 사용 */
html, body, .stApp, [class*="css"], [data-testid="stMarkdownContainer"] {{
  font-family: Pretendard, "Malgun Gothic", sans-serif;
}}
.stApp {{ background: #E6EAF0; }}
.block-container, [data-testid="stMainBlockContainer"] {{
  padding-top: 1.1rem !important;
  padding-left: 1.25rem !important;
  padding-right: 1.25rem !important;
  max-width: 100% !important;
}}
header[data-testid="stHeader"] {{ background: transparent; }}

/* 화면 위쪽 제목 띠 */
.topbar {{
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 24px;
  background: {NAVY};
  padding: 16px 18px 14px;
  margin-bottom: 16px;
  border-radius: 14px;
}}
.brand {{ font-size: 22px; font-weight: 700; color: #fff; }}
.sub {{ margin-top: 4px; color: #D5DEE8; font-size: 14px; }}
.note {{ color: #C3CEDA; font-size: 12px; white-space: nowrap; }}
.sheet-head {{ color: {NAVY}; font-size: 15px; font-weight: 700; margin: 0 0 4px; }}
.sheet-note {{ color: #4B5563; font-size: 13px; line-height: 1.5; margin: 0 0 12px; }}
.section-label {{ color: #374151; font-size: 13px; font-weight: 600; margin: 0 0 6px; }}
.quiet {{ color: {GRAY}; font-size: 14px; margin: 8px 0 0; }}

/* 배지(작은 라벨) */
.badge {{ display:inline-block; padding:3px 9px; border-radius:8px; font-size:12px; font-weight:600; }}
.badge-rag  {{ background:#E7EEF5; color:#3E5874; }}
.badge-sql  {{ background:#E5F3F1; color:{TEAL}; }}
.badge-none {{ background:#EEF1F4; color:#4B5563; }}

/* 답변 카드: user_page 가 key="answer_..." 로 만든 컨테이너 */
[class*="st-key-answer_"] {{
  background: #fff;
  border: 1px solid #E4E8EE;
  border-radius: 14px;
  padding: 14px 16px 8px;
  margin-bottom: 8px;
}}

/* 공고 상태 표시 (접수예정/접수중/마감임박/마감) */
.status {{ display:inline-block; padding:2px 7px; border-radius:8px; color:#fff; font-size:12px; font-weight:600; }}
.status-upcoming {{ background:{NAVY}; }}
.status-open   {{ background:{GREEN}; }}
.status-soon   {{ background:{AMBER}; }}
.status-closed {{ background:#9CA3AF; }}

/* 출처 번호와 출처 카드 */
.cite {{ display:inline-block; background:{SOFT}; color:#fff; border-radius:8px; font-size:11px; padding:0 6px; margin-left:2px; }}
.cite-card {{
  background: #F7F9FB;
  border: 1px solid #E6EAF0;
  border-radius: 12px;
  padding: 10px 12px;
  margin-top: 8px;
}}
.chip {{ display:inline-block; padding:3px 10px; margin:0 4px 4px 0; border-radius:999px; background:#EEF2F7; color:{NAVY}; font-size:13px; }}
.meta {{ color:{GRAY}; font-size:13px; }}
.title {{ font-weight:700; font-size:16px; margin-top: 6px; }}

/* 근거 문단 강조: user_page 가 key="evidence_..."/"para_..." 로 만든 컨테이너 */
[class*="st-key-evidence_"] {{
  background:#FFF8E8;
  border: 1px solid #F0D9A6;
  border-radius: 14px;
  padding: 10px 12px;
}}
.evidence-label {{ color:{AMBER}; font-size:12px; font-weight:700; margin-bottom: 4px; }}
[class*="st-key-para_"] {{
  padding: 10px 12px;
  background: #fff;
  border: 1px solid #E6EAF0;
  border-radius: 14px;
}}
.info-grid {{
  background: #F7F9FB;
  border: 1px solid #E6EAF0;
  border-radius: 14px;
  padding: 12px 14px;
  line-height: 1.7;
  margin: 8px 0 12px;
}}

/* 데이터 계보의 RDB 표 */
.kv-title {{ font-size:13px; font-weight:700; color:{NAVY}; margin: 10px 0 4px; }}
table.kv {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid #E6EAF0; border-radius:14px; overflow:hidden; margin-bottom:8px; }}
table.kv th, table.kv td {{ text-align:left; font-size:13px; padding:6px 8px; border-bottom:1px solid #EEF2F6; vertical-align:top; }}
table.kv th {{ width:38%; color:{GRAY}; font-weight:600; background:#F8FAFC; }}

/* Streamlit 기본 부품의 모서리와 버튼 색 */
[data-testid="stVerticalBlock"] {{ border-radius: 14px !important; }}
[data-testid="stChatMessage"] {{ border-radius: 14px; }}
[data-testid="stChatInput"] > div {{ border-radius: 14px !important; }}
[data-testid="stExpander"] details {{ border-radius: 14px !important; overflow: hidden; }}
[data-testid="stLinkButton"] a,
a[data-testid="stBaseLinkButton-secondary"] {{ border-radius: 10px !important; }}

button[data-testid="stBaseButton-secondary"],
button[data-testid="stBaseButton-primary"] {{ border-radius: 10px; font-weight: 500; }}
button[data-testid="stBaseButton-secondary"] {{ background:#fff; color:#1F2937; border:1px solid #D1D5DB; }}
button[data-testid="stBaseButton-secondary"]:hover {{ border-color:{SOFT}; color:#3E5874; background:#fff; }}
button[data-testid="stBaseButton-primary"] {{ background:{SOFT}; border:1px solid {SOFT}; color:#fff; }}
button[data-testid="stBaseButton-primary"]:hover {{ background:#5C7694; border-color:#5C7694; color:#fff; }}
</style>
"""

STATUS_LABEL = {"upcoming": "접수예정", "open": "접수중", "soon": "마감임박", "closed": "마감"}
TYPE_BADGE = {
    "rag": ("공고 근거 답변", "badge-rag"),
    "sql": ("숫자 답변 (DB에서 직접 조회)", "badge-sql"),
    "no_answer": ("근거 없음", "badge-none"),
}


def apply_css() -> None:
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
    """답변 종류(공고 근거 답변, 근거 없음 등)를 배지 HTML로 돌려줍니다."""
    label, cls = TYPE_BADGE.get(answer_type, ("", "badge-none"))
    return f'<span class="badge {cls}">{label}</span>'


def status_badge(status: str) -> str:
    """공고 접수 상태(open/soon/closed)를 색 배지 HTML로 돌려줍니다."""
    return f'<span class="status status-{status}">{STATUS_LABEL.get(status, status)}</span>'


def chips(items: list) -> str:
    """조건 목록을 칩 모양 HTML로 이어 붙입니다."""
    return "".join(f'<span class="chip">{esc(i)}</span>' for i in items)


def header(is_mock: bool = True) -> None:
    """화면 위쪽 제목 띠. 서비스 이름, 짧은 설명, 데이터 안내를 둡니다.

    Args:
        is_mock: 가짜 데이터로 동작 중인지 여부. 참이면 가상 데이터라고 알리고,
            거짓이면 원문 공고를 확인하라고 안내합니다.
    """
    note = "시연용 · 가상 데이터" if is_mock else "기업마당 공고 기준 · 신청 전 원문 확인"
    st.markdown(
        f"""
        <div class="topbar">
          <div>
            <div class="brand">지원사업 찾기</div>
            <div class="sub">질문하면 관련 공고와 근거 문단을 함께 보여 줍니다.</div>
          </div>
          <div class="note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kv_table(title: str, rows: dict) -> str:
    """항목 이름과 값을 두 칸으로 보여 주는 작은 표 HTML을 돌려줍니다.

    Args:
        title: 표 위에 붙일 제목.
        rows: 항목 이름과 값. 값이 비어 있으면 "정보 없음"으로 보입니다.
    """
    body = "".join(f"<tr><th>{esc(key)}</th><td>{esc(value)}</td></tr>" for key, value in rows.items())
    return f"<div class='kv-title'>{esc(title)}</div><table class='kv'>{body}</table>"
