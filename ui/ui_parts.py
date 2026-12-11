"""
ui_parts.py  ─ 여러 화면에서 같이 쓰는 '화면 조각'과 디자인(CSS)

- 색상·글꼴 같은 디자인은 CSS 한 곳에 모아 두었습니다.
- 배지(작은 라벨), 공고 상태 표시처럼 반복되는 모양은 함수로 만들어 재사용합니다.
"""

import html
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

/* 공고 상태 표시 (접수중/마감임박/마감) */
.status {{ display:inline-block; padding:1px 8px; border-radius:999px; color:#fff; font-size:12px; }}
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
.evidence {{ background:#FEF3C7; border-radius:6px; padding:8px 10px; }}
.evidence-label {{ color:{AMBER}; font-size:11px; font-weight:700; }}
.para {{ padding:8px 10px; border-radius:6px; background:#FFFFFF; }}
</style>
"""

STATUS_LABEL = {"open": "접수중", "soon": "마감임박", "closed": "마감"}
TYPE_BADGE = {
    "rag": ("공고 근거 답변", "badge-rag"),
    "sql": ("숫자 답변 (DB에서 직접 조회)", "badge-sql"),
    "no_answer": ("근거 없음", "badge-none"),
}


def apply_css():
    """페이지 맨 위에서 한 번 불러 디자인을 적용합니다."""
    st.markdown(CSS, unsafe_allow_html=True)


def esc(text) -> str:
    """사용자 입력이나 데이터 속 특수문자(<, > 등)를 안전하게 바꿉니다."""
    return html.escape(str(text))


def type_badge(answer_type: str) -> str:
    label, cls = TYPE_BADGE.get(answer_type, ("", "badge-none"))
    return f'<span class="badge {cls}">{label}</span>'


def status_badge(status: str) -> str:
    return f'<span class="status status-{status}">{STATUS_LABEL.get(status, status)}</span>'


def chips(items) -> str:
    return "".join(f'<span class="chip">{esc(i)}</span>' for i in items)


def header(data_time: str):
    """모든 화면 위쪽의 서비스 이름과 데이터 기준 시각"""
    left, right = st.columns([3, 2])
    left.markdown("### 지원사업 찾기 도우미")
    right.markdown(f'<div style="text-align:right;padding-top:14px" class="meta">공고 데이터 기준: {esc(data_time)} KST</div>',
                   unsafe_allow_html=True)
    st.caption("화면 시안입니다. 공고명·기관·수치는 모두 가상 데이터입니다.")
