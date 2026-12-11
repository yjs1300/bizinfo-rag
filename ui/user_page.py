"""
user_page.py  ─ 사용자 화면
  C1 검색 홈      : 회사 조건 + 질문 입력, 예시 질문, 공고 둘러보기
  C2 결과·답변     : 왼쪽 답변(대화), 오른쪽 관련 공고 목록
  C3 공고 상세     : 오른쪽 목록 자리에 상세 표시, 근거 문단 강조

[Streamlit 동작 방식 한 줄 요약]
버튼을 누르거나 값을 바꿀 때마다 이 파일 전체가 위에서 아래로 다시 실행됩니다.
그래서 '기억해야 하는 값'(현재 화면, 대화 기록 등)은 st.session_state 에 저장합니다.
"""

from datetime import datetime
import uuid

import streamlit as st

import api_client
import ui_parts as ui

# ─────────────────────────────────────────────
# 0. 선택지 (화면의 선택 상자에 나오는 값)
#    ※ 실제 DB의 항목 이름과 맞춰야 합니다 (팀 확인 사항)
# ─────────────────────────────────────────────
REGIONS = ["전체", "서울", "경기", "인천", "부산", "대구", "광주", "대전"]
INDUSTRIES = ["전체", "도소매업", "제조업", "음식점업", "서비스업", "정보통신업"]
YEARS = ["전체", "예비창업", "1년 미만", "1~2년", "3~7년", "7년 초과"]
SIZES = ["전체", "소상공인", "소기업", "중기업"]

EXAMPLES = [
    ("찾기", "온라인 판매에 도움 되는 지원사업 있어?"),
    ("설명", "디지털 전환 바우처 신청 조건 쉽게 알려줘"),
    ("숫자", "이번 달 마감되는 공고 몇 건이야?"),
    ("답 없음", "내년에 어떤 지원사업이 나올지 예측해줘"),
]
BIZINFO_URL = "https://www.bizinfo.go.kr"


# ─────────────────────────────────────────────
# 1. 기억해 둘 값(session_state) 준비
# ─────────────────────────────────────────────
ss = st.session_state
ss.setdefault("screen", "home")          # "home"(C1) 또는 "result"(C2)
ss.setdefault("history", [])             # 대화 기록: [{"q": 질문, "resp": 서버 응답}]
ss.setdefault("pending", None)           # 처리할 질문: {"q":..., "focus": 공고ID 또는 None}
ss.setdefault("detail_id", None)         # 오른쪽에 상세를 열어 둔 공고 ID (C3)
ss.setdefault("session_id", str(uuid.uuid4()))
# 회사 조건 기본값. (선택 상자의 key로 직접 저장하지 않는 이유: Streamlit은 화면에서
# 사라진 선택 상자의 값을 지워 버리기 때문에, 결과 화면으로 넘어가면 조건이 없어집니다.)
ss.setdefault("prof", {"region": "서울", "industry": "도소매업", "years": "1~2년", "size": "소상공인"})


def profile() -> dict:
    """현재 선택된 회사 조건을 서버에 보낼 형태로 돌려줍니다."""
    return dict(ss.prof)


# ─────────────────────────────────────────────
# 2. 버튼을 눌렀을 때 실행되는 함수들 (on_click 콜백)
# ─────────────────────────────────────────────
def start_question(q: str, focus: str | None = None):
    """질문을 '처리 대기'에 올리고 결과 화면으로 이동합니다."""
    if q and q.strip():
        ss.pending = {"q": q.strip(), "focus": focus}
        ss.screen = "result"
        ss.detail_id = None


def browse_notice(notice_id: str, title: str):
    """첫 화면의 공고 카드를 눌렀을 때: 질문 없이 공고 상세부터 보여 줍니다."""
    ss.history.append({"q": None, "resp": {"answer_type": "browse", "notice_id": notice_id, "title": title}})
    ss.screen = "result"
    ss.detail_id = notice_id


def open_detail(notice_id: str):
    ss.detail_id = notice_id


def close_detail():
    ss.detail_id = None


def go_home():
    ss.screen = "home"
    ss.detail_id = None


def retry_without_region(q: str):
    """조건에 맞는 공고가 없을 때: 지역 조건을 빼고 다시 질문합니다."""
    ss.prof["region"] = "전체"
    start_question(q)


def latest(kind=None):
    """대화 기록 중 가장 최근 응답을 찾습니다 (kind를 주면 그 종류만)."""
    for item in reversed(ss.history):
        r = item["resp"]
        if kind is None or r.get("answer_type") in kind:
            return item
    return None


# ─────────────────────────────────────────────
# 3. C1 검색 홈
# ─────────────────────────────────────────────
def render_home():
    st.markdown("## 우리 회사에 맞는 지원사업을 찾아보세요")
    st.caption("회사 조건을 고르고 궁금한 것을 문장으로 물어보세요. 모든 답변에는 근거 공고가 함께 표시됩니다.")

    # ① 내 회사 조건
    with st.container(border=True):
        st.markdown("**내 회사 조건** <span class='meta'>· 고르면 조건에 맞는 공고만 찾습니다 (선택)</span>",
                    unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        pr = ss.prof
        pr["region"] = c1.selectbox("지역", REGIONS, index=REGIONS.index(pr["region"]))
        pr["industry"] = c2.selectbox("업종", INDUSTRIES, index=INDUSTRIES.index(pr["industry"]))
        pr["years"] = c3.selectbox("업력", YEARS, index=YEARS.index(pr["years"]))
        pr["size"] = c4.selectbox("기업 규모", SIZES, index=SIZES.index(pr["size"]))

    # ② 질문 입력 (form 을 쓰면 Enter 키로도 전송됩니다)
    with st.form("ask_form", clear_on_submit=True, border=False):
        col_q, col_b = st.columns([6, 1])
        q = col_q.text_input("질문", placeholder="예: 온라인 판매에 도움 되는 지원사업 있어?",
                             label_visibility="collapsed")
        if col_b.form_submit_button("검색", type="primary", use_container_width=True):
            start_question(q)
            st.rerun()

    # ③ 예시 질문
    st.caption("이런 질문을 해 보세요")
    cols = st.columns(2)
    for i, (tag, ex) in enumerate(EXAMPLES):
        cols[i % 2].button(f"[{tag}]  {ex}", key=f"ex_{i}", use_container_width=True,
                           on_click=start_question, args=(ex,))

    # ④ 공고 둘러보기 (질문 없이 시작하는 입구)
    tab_soon, tab_new = st.tabs(["마감 임박 공고", "새로 올라온 공고"])
    for tab, kind in ((tab_soon, "soon"), (tab_new, "new")):
        with tab:
            items = api_client.home_notices(kind)
            if not items:
                st.caption("표시할 공고가 없습니다.")
            cols = st.columns(3)
            for i, n in enumerate(items):
                with cols[i % 3].container(border=True):
                    st.markdown(f"{ui.status_badge(n['status'])} <span class='meta'>{n['d_day']} · ~{n['apply_end']}</span>"
                                f"<div class='title'>{ui.esc(n['title'])}</div>"
                                f"<div class='meta'>{ui.esc(n['agency'])} · {ui.esc(n['category'])}</div>",
                                unsafe_allow_html=True)
                    st.button("이 공고 보기", key=f"home_{kind}_{n['notice_id']}",
                              on_click=browse_notice, args=(n["notice_id"], n["title"]))

    # ⑤ 답변 방식 안내
    with st.container(border=True):
        st.markdown("**이 서비스는 이렇게 답변합니다**")
        a, b, c = st.columns(3)
        a.markdown("**1. 조건에 맞는 공고만 찾습니다**  \n<span class='meta'>지역·업종·업력 조건으로 먼저 거른 뒤, 질문과 뜻이 비슷한 공고를 찾습니다.</span>", unsafe_allow_html=True)
        b.markdown("**2. 근거와 함께 답합니다**  \n<span class='meta'>답변마다 출처 공고 번호를 달고, 원문에서 근거가 된 문단을 강조해 보여 줍니다.</span>", unsafe_allow_html=True)
        c.markdown("**3. 모르면 모른다고 합니다**  \n<span class='meta'>공고에 없는 내용은 지어내지 않습니다. 건수 같은 숫자는 DB에서 직접 셉니다.</span>", unsafe_allow_html=True)

    # ⑥ 하단 안내
    st.divider()
    st.caption("데이터 출처: 기업마당 지원사업 공고 · 이 서비스는 공고 탐색을 돕는 도구입니다. "
               "최종 신청 자격과 제출 서류는 반드시 원문 공고에서 확인하세요.")


# ─────────────────────────────────────────────
# 4. C2 결과·답변: 왼쪽 답변 그리기
# ─────────────────────────────────────────────
def render_answer(resp: dict, idx: int, question: str | None):
    """서버 응답(resp)의 answer_type 에 따라 다른 모양으로 그립니다."""
    t = resp.get("answer_type")

    if t == "rag":  # 공고 근거 답변
        st.markdown(ui.type_badge("rag"), unsafe_allow_html=True)
        st.markdown(resp["answer"])
        for line in resp.get("answer_lines", []):
            # 문장 끝의 [1] 같은 표시를 남색 출처 번호로 바꿔서 보여 줌
            for c in resp["citations"]:
                line = line.replace(f"[{c['n']}]", f"<span class='cite'>{c['n']}</span>")
            st.markdown(f"- {line}", unsafe_allow_html=True)
        if resp.get("note"):
            st.caption(resp["note"])
        st.markdown("**출처**")
        for c in resp["citations"]:
            col_t, col_b = st.columns([4, 1])
            col_t.markdown(f"[{c['n']}] {ui.esc(c['title'])} · {ui.esc(c['agency'])}  \n"
                           f"<span class='meta'>근거 항목: {ui.esc(c['field'])} — “{ui.esc(c['snippet'])}”</span>",
                           unsafe_allow_html=True)
            col_b.button("원문 보기", key=f"cite_{idx}_{c['n']}", use_container_width=True,
                         on_click=open_detail, args=(c["notice_id"],))
        fb, info = st.columns([2, 3])
        with fb:
            st.feedback("thumbs", key=f"fb_{idx}")  # 도움이 됐나요? (평가 지표 보조 자료)
        info.caption(f"응답 {resp.get('latency_ms', 0) / 1000:.1f}초 · 참조 공고 {len(resp['citations'])}건")

    elif t == "sql":  # 숫자 답변
        agg = resp["aggregate"]
        st.markdown(ui.type_badge("sql"), unsafe_allow_html=True)
        st.metric(agg["label"], f"{agg['value']}{agg['unit']}")
        st.markdown(ui.chips(agg["conditions"]), unsafe_allow_html=True)
        st.caption("이 숫자는 DB에서 직접 센 값입니다. AI가 어림한 값이 아닙니다. 해당 공고는 오른쪽 목록에서 확인하세요.")

    elif t == "no_answer":  # 답 없음
        st.markdown(ui.type_badge("no_answer"), unsafe_allow_html=True)
        st.info(resp.get("answer", "보유한 공고에서 근거를 찾지 못했습니다."))
        b1, b2, b3 = st.columns(3)
        if resp.get("reason") == "no_match" and ss.prof["region"] != "전체" and question:
            b1.button("지역 조건 빼고 다시 찾기", key=f"wide_{idx}", on_click=retry_without_region, args=(question,))
        b2.button("질문 예시 보기", key=f"home_{idx}", on_click=go_home)
        b3.link_button("기업마당에서 직접 찾기", BIZINFO_URL)

    elif t == "error":  # 오류
        st.error("답변을 만드는 중 문제가 생겼습니다. 찾아 둔 공고 목록은 오른쪽에서 확인할 수 있습니다.")
        if resp.get("error_message"):
            st.caption(resp["error_message"])
        if question:
            st.button("다시 시도", key=f"retry_{idx}", on_click=start_question, args=(question,))

    elif t == "browse":  # 공고 카드로 들어온 경우
        st.markdown('<span class="badge badge-none">공고 둘러보기</span>', unsafe_allow_html=True)
        st.markdown(f"**「{ui.esc(resp['title'])}」 공고를 열었습니다**")
        st.caption("오른쪽에서 공고 내용을 확인하고, 궁금한 점은 아래 버튼이나 입력창으로 물어보세요.")
        cols = st.columns(3)
        for i, label in enumerate(["신청 조건 쉽게 알려줘", "지원 내용 요약해줘", "우리 회사도 신청할 수 있어?"]):
            cols[i].button(label, key=f"browse_{idx}_{i}", use_container_width=True,
                           on_click=start_question, args=(f"「{resp['title']}」 {label}", resp["notice_id"]))


# ─────────────────────────────────────────────
# 5. C2 오른쪽: 관련 공고 목록
# ─────────────────────────────────────────────
def render_notice_list():
    item = latest()
    notices = item["resp"].get("notices", []) if item else []
    if not notices:
        st.caption("이 질문과 관련된 공고가 없습니다.")
        return

    head, sort_col = st.columns([1, 1])
    head.markdown(f"**관련 공고** <span class='meta'>{len(notices)}건</span>", unsafe_allow_html=True)
    sort = sort_col.radio("정렬", ["관련도순", "마감임박순"], horizontal=True, label_visibility="collapsed", key="sort")
    if sort == "마감임박순":
        notices = sorted(notices, key=lambda n: (n["status"] == "closed", n["apply_end"]))

    for n in notices:
        with st.container(border=True):
            cite = f" <span class='cite'>출처 {n['cited_n']}</span>" if n.get("cited_n") else ""
            st.markdown(f"{ui.status_badge(n['status'])} <span class='meta'>{n['d_day']}</span>{cite}"
                        f"<div class='title'>{ui.esc(n['title'])}</div>"
                        f"<div class='meta'>{ui.esc(n['agency'])} · {ui.esc(n['category'])} · ~{n['apply_end']}</div>",
                        unsafe_allow_html=True)
            st.button("상세 보기", key=f"detail_{n['notice_id']}", on_click=open_detail, args=(n["notice_id"],))


# ─────────────────────────────────────────────
# 6. C3 공고 상세 (오른쪽 목록 자리에 표시)
# ─────────────────────────────────────────────
def render_detail(notice_id: str):
    st.button("← 목록으로", on_click=close_detail)
    n = api_client.get_notice(notice_id)
    if n.get("error"):
        st.error("공고 정보를 불러오지 못했습니다.")
        return

    # 가장 최근 '공고 근거 답변'에서 이 공고의 어떤 문단이 근거였는지 찾기
    evidence = {}
    item = latest(kind=("rag",))
    if item:
        evidence = {c["chunk_id"]: c["n"] for c in item["resp"]["citations"] if c["notice_id"] == notice_id}

    if n["status"] == "closed":
        st.warning("접수가 마감된 공고입니다.")
    st.markdown(f"{ui.status_badge(n['status'])} <span class='meta'>{n['notice_id']}</span>", unsafe_allow_html=True)
    st.markdown(f"#### {ui.esc(n['title'])}")
    with st.container(border=True):
        st.markdown(
            f"<span class='meta'>기관</span>&nbsp;&nbsp;{ui.esc(n['agency'])}<br>"
            f"<span class='meta'>신청기간</span>&nbsp;&nbsp;{n['apply_start']} ~ {n['apply_end']}<br>"
            f"<span class='meta'>지원대상</span>&nbsp;&nbsp;{ui.esc(n['target_text'])}<br>"
            f"<span class='meta'>지역</span>&nbsp;&nbsp;{', '.join(n['regions'])}<br>"
            f"<span class='meta'>지원분야</span>&nbsp;&nbsp;{ui.esc(n['category'])}",
            unsafe_allow_html=True)
    st.markdown("**공고 본문**")
    for chunk in n["body"]:
        if chunk["chunk_id"] in evidence:  # 답변 근거가 된 문단은 노랗게 강조
            st.markdown(f"<div class='evidence'><div class='evidence-label'>답변 근거 [{evidence[chunk['chunk_id']]}]</div>"
                        f"{ui.esc(chunk['text'])}</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='para'>{ui.esc(chunk['text'])}</div>", unsafe_allow_html=True)
    st.link_button("기업마당 원문 보기 ↗", n.get("url", BIZINFO_URL))


# ─────────────────────────────────────────────
# 7. C2 결과 화면 전체
# ─────────────────────────────────────────────
def render_result():
    # 위쪽: 적용 중인 조건 + 조건 수정
    p = profile()
    bar, btn = st.columns([6, 1])
    bar.markdown("<span class='meta'>적용 조건</span> " +
                 ui.chips([p["region"], p["industry"], "업력 " + p["years"], p["size"]]), unsafe_allow_html=True)
    btn.button("조건 수정", on_click=go_home, use_container_width=True)

    left, right = st.columns([3, 2], gap="large")

    with left:
        # 처리 대기 중인 질문이 있으면 서버에 보내고 기록에 추가
        if ss.pending:
            q, focus = ss.pending["q"], ss.pending["focus"]
            with st.chat_message("user"):
                st.markdown(q)
            with st.spinner("공고 검색 중 → 답변 작성 중"):
                resp = api_client.ask(q, profile(), ss.session_id, focus)
            ss.history.append({"q": q, "resp": resp})
            ss.pending = None
            if focus:
                ss.detail_id = focus
            st.rerun()  # 기록에 추가했으니 화면을 다시 그림

        # 대화 기록 그리기
        for idx, item in enumerate(ss.history):
            if item["q"]:
                with st.chat_message("user"):
                    st.markdown(item["q"])
            with st.chat_message("assistant"):
                render_answer(item["resp"], idx, item["q"])

    with right:
        with st.container(border=True):
            if ss.detail_id:
                render_detail(ss.detail_id)
            else:
                render_notice_list()

    # 아래쪽에 고정되는 후속 질문 입력창
    follow = st.chat_input("이어서 질문하기… (예: 매출 기준도 있어?)")
    if follow:
        start_question(follow)
        st.rerun()


# ─────────────────────────────────────────────
# 8. 실제 실행: 현재 화면에 맞는 함수를 부름
# ─────────────────────────────────────────────
ui.header(api_client.get_stats().get("last_refresh", datetime.now().strftime("%Y-%m-%d %H:%M")))
if ss.screen == "home":
    render_home()
else:
    render_result()
