"""
user_page.py  ─ MVP 사용자 화면

질문하면 왼쪽에 답변, 오른쪽에 관련 공고가 나옵니다.
출처의 '원문 보기'를 누르면 오른쪽에 공고 상세가 열리고,
그 안에서 데이터 계보(답이 어느 데이터에서 나왔는지)를 펼칠 수 있습니다.

[Streamlit 동작 방식]
버튼을 누르거나 값을 바꿀 때마다 이 파일이 위에서 아래로 다시 실행됩니다.
그래서 대화 기록처럼 기억해야 하는 값은 st.session_state 에 저장합니다.
session_state 는 이 브라우저 창에서만 유지되는 메모장입니다.
"""

import uuid

import streamlit as st

import api_client
import ui_parts as ui

EXAMPLES = [
    "업력 2년, 연 매출 5억인데 신청할 수 있는 사업 있어?",
    "내년 공고 예측해줘",
]
BIZINFO_URL = "https://www.bizinfo.go.kr"


def main() -> None:
    """화면 전체를 그립니다. 왼쪽은 질문과 답변, 오른쪽은 공고 목록이나 상세입니다."""
    ss = st.session_state
    ss.setdefault("history", [])       # [{"q": 질문, "resp": 서버 응답}]
    ss.setdefault("pending", None)     # {"q": 질문, "focus": 직전 공고 ID 또는 None}
    ss.setdefault("detail_id", None)   # 오른쪽에 열어 둔 공고 ID
    ss.setdefault("detail_citations", [])  # 열어 둔 공고가 근거로 쓰인 출처
    ss.setdefault("session_id", str(uuid.uuid4()))

    ui.header(api_client.USE_MOCK)

    empty = not ss.history and ss.pending is None
    left, right = st.columns([3, 2], gap="medium")
    with left:
        if empty:
            render_examples()
        render_chat()
    with right:
        with st.container(border=True):
            if ss.detail_id:
                render_detail(ss.detail_id)
            elif empty:
                render_home_board()
            else:
                render_notice_list()

    follow = st.chat_input("이어서 질문하기… (예: 제출 서류는 뭐야?)")
    if follow:
        start_question(follow, last_focus())
        st.rerun()


def start_question(q: str, focus: str | None = None) -> None:
    """질문을 처리 대기에 올립니다. 화면이 다시 그려지면서 서버에 보냅니다."""
    ss = st.session_state
    if q and q.strip():
        ss.pending = {"q": q.strip(), "focus": focus}
        ss.detail_id = None


def open_detail(announcement_id: str, citations: list[dict]) -> None:
    """오른쪽에 공고 상세를 엽니다.

    Args:
        announcement_id: 열 공고 ID.
        citations: 버튼이 속한 답변의 출처 목록. 이전 답변을 눌러도 그 답변의 근거를 보여 주기 위해 받습니다.
    """
    ss = st.session_state
    ss.detail_id = announcement_id
    ss.detail_citations = [c for c in citations if c["announcement_id"] == announcement_id]


def close_detail() -> None:
    """오른쪽 공고 상세를 닫고 목록으로 돌아갑니다."""
    st.session_state.detail_id = None


def latest(kind: tuple[str, ...] | None = None) -> dict | None:
    """대화 기록에서 가장 최근 응답을 찾습니다. kind를 주면 그 answer_type만 봅니다."""
    for item in reversed(st.session_state.history):
        if kind is None or item["resp"].get("answer_type") in kind:
            return item
    return None


def last_focus() -> str | None:
    """이어서 질문할 때, 직전 근거 답변의 첫 공고를 가짜 데이터가 이어 받게 합니다."""
    item = latest(kind=("rag",))
    citations = item["resp"].get("citations", []) if item else []
    return citations[0]["announcement_id"] if citations else None


def render_examples() -> None:
    """질문하기 전, 바로 눌러 볼 예시 질문과 입력 안내를 보여 줍니다."""
    with st.container(border=True):
        st.markdown(
            "<div class='sheet-head'>예시 질문</div>"
            "<p class='sheet-note'>버튼을 누르거나 아래 입력창에 직접 적어도 됩니다. "
            "업력, 매출, 지역은 질문 문장 안에 적습니다. "
            "답은 가진 공고에서만 만들고, 공고에 없으면 근거 없음으로 표시합니다.</p>",
            unsafe_allow_html=True)
        for i, ex in enumerate(EXAMPLES):
            st.button(ex, key=f"ex_{i}", width="stretch", on_click=start_question, args=(ex,))


def render_chat() -> None:
    """대기 중인 질문을 서버에 보내고, 지금까지의 질문과 답변을 그립니다."""
    ss = st.session_state
    if ss.pending:
        q, focus = ss.pending["q"], ss.pending["focus"]
        with st.chat_message("user"):
            st.markdown(q)
        with st.spinner("공고 검색 중 → 답변 작성 중"):
            resp = api_client.ask(q, ss.session_id, focus)
        ss.history.append({"q": q, "resp": resp})
        ss.pending = None
        st.rerun()

    for idx, item in enumerate(ss.history):
        with st.chat_message("user"):
            st.markdown(item["q"])
        with st.chat_message("assistant"):
            render_answer(item["resp"], idx)


def render_answer(resp: dict, idx: int) -> None:
    """answer_type 에 따라 답 모양을 바꿉니다.

    Args:
        resp: 서버 응답(AskResponse 모양).
        idx: 대화 기록 안의 순서. 버튼과 카드의 key를 겹치지 않게 만듭니다.
    """
    t = resp.get("answer_type")

    if t == "rag":
        citations = resp.get("citations", [])
        with st.container(key=f"answer_{idx}"):
            st.markdown(ui.type_badge("rag"), unsafe_allow_html=True)
            st.markdown(ui.body_markdown(resp.get("answer", "")))
            for line in resp.get("answer_lines", []):
                st.markdown(f"- {ui.answer_line(line, citations)}", unsafe_allow_html=True)
        st.markdown("<div class='section-label'>출처</div>", unsafe_allow_html=True)
        for c in citations:
            col_t, col_b = st.columns([4, 1])
            col_t.markdown(
                f"<div class='cite-card'><span class='cite'>{c['n']}</span> "
                f"{ui.esc(c['title'])} · {ui.esc(c['agency'])}<br>"
                f"<span class='meta'>근거 항목: {ui.esc(c['field'])} — “{ui.snippet(c['snippet'])}”</span></div>",
                unsafe_allow_html=True)
            col_b.button("원문 보기", key=f"cite_{idx}_{c['n']}", type="primary", width="stretch",
                         on_click=open_detail, args=(c["announcement_id"], citations))
        st.caption(f"응답 {resp.get('latency_ms', 0) / 1000:.1f}초 · 참조 공고 {len(citations)}건")

    elif t == "no_answer":
        with st.container(key=f"answer_{idx}"):
            st.markdown(ui.type_badge("no_answer"), unsafe_allow_html=True)
            st.markdown(ui.esc(resp.get("answer") or "보유한 공고에서 근거를 찾지 못했습니다."))

    elif t == "error":
        st.error(resp.get("error_message") or "답변을 만들지 못했습니다.")


def render_notice_card(n: dict, key: str, citations: list[dict]) -> None:
    """공고 한 건을 상태·마감·제목·기관과 '상세 보기' 버튼으로 그립니다.

    Args:
        n: 공고 카드 정보(서버의 notices 항목 모양).
        key: 버튼 key. 목록마다 겹치지 않게 앞머리를 다르게 줍니다.
        citations: 상세를 열 때 함께 넘길 출처 목록.
    """
    cite = f" <span class='cite'>출처 {n['cited_n']}</span>" if n.get("cited_n") else ""
    # 접수 전 공고는 언제부터 신청할 수 있는지 알 수 있게 기간을 함께 보여 줍니다.
    period = (f"신청 {ui.esc(n.get('apply_start'))} ~ {ui.esc(n['apply_end'])}" if n["status"] == "upcoming"
              else f"마감 {ui.esc(n['apply_end'])}")
    st.markdown(
        f"{ui.status_badge(n['status'])} <span class='meta'>{n.get('d_day') or ''}</span>{cite}"
        f"<div class='title'>{ui.esc(n['title'])}</div>"
        f"<div class='meta'>{ui.esc(n['agency'])} · {ui.esc(n['category'])} · {period}</div>",
        unsafe_allow_html=True)
    st.button("상세 보기", key=key, on_click=open_detail, args=(n["announcement_id"], citations))


def render_home_board() -> None:
    """질문을 하기 전, 오른쪽에 접수 중인 공고 몇 건을 보여 줍니다.

    서버에 목록 API가 없으면 빈 목록이 오므로 안내 문구만 보여 줍니다.
    """
    st.markdown("<div class='sheet-head'>접수 중인 공고</div>", unsafe_allow_html=True)
    notices = api_client.home_notices("soon") or api_client.home_notices("new")
    if not notices:
        st.markdown("<p class='quiet'>질문하면 조건에 맞는 공고가 여기 표시됩니다.</p>", unsafe_allow_html=True)
        return
    st.caption("질문을 하면 이 목록이 조건에 맞는 공고로 바뀝니다.")
    for n in notices:
        render_notice_card(n, f"home_{n['announcement_id']}", [])


def render_notice_list() -> None:
    """가장 최근 답변의 관련 공고 목록을 그립니다."""
    item = latest()
    notices = item["resp"].get("notices", []) if item else []
    if not notices:
        st.markdown("<p class='quiet'>관련 공고가 여기 표시됩니다.</p>", unsafe_allow_html=True)
        return

    st.markdown(f"**관련 공고** <span class='meta'>{len(notices)}건</span>", unsafe_allow_html=True)
    for n in notices:
        with st.container(border=True):
            render_notice_card(n, f"detail_{n['announcement_id']}", item["resp"].get("citations", []))


def render_detail(announcement_id: str) -> None:
    """공고 정보, 근거 문단, 데이터 계보를 오른쪽 패널에 그립니다."""
    st.button("← 목록으로", on_click=close_detail)
    citations = st.session_state.detail_citations
    n = api_client.get_notice(announcement_id, [c["chunk_id"] for c in citations])
    if n.get("error"):
        st.error("공고 정보를 불러오지 못했습니다.")
        return

    evidence_n = {c["chunk_id"]: c["n"] for c in citations}
    st.markdown(f"{ui.status_badge(n['status'])} <span class='meta'>{n['announcement_id']}</span>",
                unsafe_allow_html=True)
    st.markdown(f"#### {ui.esc(n['title'])}")
    st.markdown(
        f"<div class='info-grid'>"
        f"<span class='meta'>기관</span>&nbsp;&nbsp;{ui.esc(n['agency'])}<br>"
        f"<span class='meta'>신청기간</span>&nbsp;&nbsp;{ui.esc(n['apply_start'])} ~ {ui.esc(n['apply_end'])}<br>"
        f"<span class='meta'>지원대상</span>&nbsp;&nbsp;{ui.esc(n['target_text'])}<br>"
        f"<span class='meta'>지역</span>&nbsp;&nbsp;{ui.esc(', '.join(n['regions']))}<br>"
        f"<span class='meta'>지원분야</span>&nbsp;&nbsp;{ui.esc(n['category'])}</div>",
        unsafe_allow_html=True)
    st.markdown("**공고 본문**")
    if n.get("body"):
        st.caption("근거가 된 문단과 그 앞뒤만 보여 줍니다. 공고 전체 본문은 아닙니다.")
    else:
        st.caption("이 공고는 답변의 근거로 쓰이지 않아 본문을 보여 주지 않습니다. 원문에서 확인해 주세요.")
    for chunk in n.get("body", []):
        cite_n = evidence_n.get(chunk["chunk_id"])
        if chunk.get("is_evidence") or cite_n:
            label = f"답변 근거 [{cite_n}]" if cite_n else "답변 근거"
            with st.container(key=f"evidence_{chunk['chunk_id']}"):
                st.markdown(f"<div class='evidence-label'>{label} · {ui.esc(chunk['section_title'])}</div>",
                            unsafe_allow_html=True)
                st.markdown(ui.body_markdown(chunk["text"]))
        else:
            with st.container(key=f"para_{chunk['chunk_id']}"):
                st.markdown(f"<span class='meta'>{ui.esc(chunk['section_title'])}</span>", unsafe_allow_html=True)
                st.markdown(ui.body_markdown(chunk["text"]))

    if citations:
        render_lineage(citations)
    st.link_button("기업마당 원문 보기 ↗", n.get("source_url") or BIZINFO_URL)


def render_lineage(citations: list[dict]) -> None:
    """답변 → 공고 → 검색용 문단 → 원래 표 순서로 데이터가 이어진 길을 보여 줍니다.

    검색 저장소가 Qdrant가 아니면 서버가 qdrant 를 null 로 주므로 그 단계를 건너뜁니다.
    유사도 점수는 팀 결정에 따라 보여 주지 않습니다.
    """
    with st.expander("데이터 계보 펼치기"):
        st.caption("이 답변에 쓴 문단이 어디에서 왔는지 거꾸로 따라갑니다. "
                   "RDB는 공고가 처음에 저장된 표입니다.")
        for c in citations:
            lin = api_client.get_lineage(c["chunk_id"])
            if lin.get("error"):
                st.warning(f"출처 [{c['n']}]의 계보를 불러오지 못했습니다.")
                continue
            ann = lin["announcement"]
            rdb = lin["rdb"]
            st.markdown(f"**답변 [{c['n']}]**")
            st.markdown(f"- 참조한 공고: `{ann['announcement_id']}` · {ui.esc(ann['title'])}",
                        unsafe_allow_html=True)
            if lin.get("qdrant"):
                payload = lin["qdrant"]["payload"]
                st.markdown(f"- 검색용 문단 (Qdrant 청크): `{payload['chunk_id']}` · "
                            f"{ui.esc(payload['section_title'])}", unsafe_allow_html=True)
                st.caption("Qdrant는 검색용으로 문단을 넣어 둔 저장소입니다.")
            st.markdown("<div class='section-label'>원래 저장된 표 (RDB)</div>", unsafe_allow_html=True)
            tables = ui.kv_table("document_chunks · 본문을 나눈 문단 한 줄", rdb["document_chunks"])
            if rdb["documents"]:
                tables += ui.kv_table("documents · 원본 파일", rdb["documents"])
            tables += ui.kv_table("announcements · 공고 정보", rdb["announcements"])
            st.markdown(tables, unsafe_allow_html=True)
            if not rdb["documents"]:
                st.caption("첨부 파일이 아니라 기업마당이 제공한 사업개요에서 온 문단입니다.")
