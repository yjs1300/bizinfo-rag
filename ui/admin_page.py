"""
admin_page.py  ─ 운영자 화면 (C4 데이터 갱신)

운영 담당자가 버튼 하나로 새로 올라오거나 바뀐 공고를 검색 데이터에 반영하고,
무엇이 몇 건 바뀌었는지 확인하는 화면입니다.
"""

import time

import pandas as pd
import streamlit as st

import api_client
import ui_parts as ui

ss = st.session_state
ss.setdefault("refresh_result", None)   # 마지막 갱신 결과

stats = api_client.get_stats()
ui.header(stats.get("last_refresh", "-"))

st.markdown("## 데이터 갱신")
st.caption("기업마당에서 신규·변경 공고를 확인하고, 바뀐 공고만 검색 데이터에 다시 반영합니다 (증분 갱신).")

# ① 현재 상태
m1, m2, m3 = st.columns(3)
m1.metric("전체 공고", f"{stats.get('total', '-'):,}건" if isinstance(stats.get("total"), int) else "-")
m2.metric("접수중 공고", f"{stats.get('open', '-'):,}건" if isinstance(stats.get("open"), int) else "-")
m3.metric("마지막 갱신 (KST)", stats.get("last_refresh", "-"))

# ② 갱신 버튼과 진행 단계
with st.container(border=True):
    left, right = st.columns([3, 2])
    left.markdown("**신규·변경 공고 반영**")
    run = right.button("신규·변경 공고 확인 및 반영", type="primary", use_container_width=True)

    if run:
        steps = ["① 기업마당에서 가져오기", "② 기존 공고와 비교", "③ 검색용으로 변환 (문서화·임베딩)", "④ 검색에 반영"]
        with st.status("갱신을 시작합니다…", expanded=True) as status:
            for s_ in steps:
                st.write(s_)
                time.sleep(0.6)  # 가짜 진행 효과 (실제 서버 연결 시 제거)
            result = api_client.run_refresh()
            if result.get("error"):
                status.update(label="갱신에 실패했습니다", state="error")
                st.error(result["error"])
            else:
                label = "갱신 완료" if not result.get("failed") else "갱신 완료 (일부 실패)"
                status.update(label=label, state="complete", expanded=False)
                ss.refresh_result = result
        st.rerun()

    # ③ 갱신 결과
    r = ss.refresh_result
    if r:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("새 공고", f"{r['new']}건")
        c2.metric("바뀐 공고", f"{r['updated']}건")
        c3.metric("마감 처리", f"{r['closed']}건")
        c4.metric("실패", f"{len(r['failed'])}건")
        # ④ 변경 내역과 실패 처리
        for ch in r.get("changes", []):
            st.caption(f"변경: {ch['notice_id']} {ch['field']} {ch['before']} → {ch['after']}")
        for f in r.get("failed", []):
            col_t, col_b = st.columns([4, 1])
            col_t.error(f"실패: {f['notice_id']} — {f['reason']}. 이 공고는 반영하지 않았습니다.")
            col_b.button("실패 건만 다시 시도", key=f"retry_{f['notice_id']}")
    else:
        st.caption("아직 이번 접속에서 갱신을 실행하지 않았습니다.")

# ⑤ 갱신 이력
st.markdown("**갱신 이력**")
logs = api_client.get_refresh_log()
if logs:
    st.dataframe(pd.DataFrame(logs), hide_index=True, use_container_width=True)
else:
    st.caption("이력이 없습니다.")
