"""
app.py  ─ 프로그램 시작 파일

실행 방법 (터미널):  streamlit run app.py

이 파일은 '어떤 화면들이 있는지'만 정하고, 실제 화면은 각 파일이 그립니다.
  - user_page.py  : 사용자 화면 (C1 검색 홈, C2 결과·답변, C3 공고 상세)
  - admin_page.py : 운영자 화면 (C4 데이터 갱신)
"""

import streamlit as st

import ui_parts as ui

# 브라우저 탭 제목과 넓은 화면 사용 설정 (반드시 가장 먼저 한 번 호출)
st.set_page_config(page_title="지원사업 찾기 도우미", layout="wide")
ui.apply_css()

# 화면 위쪽에 '사용자 / 운영자' 메뉴를 만듭니다.
pages = [
    st.Page("user_page.py", title="사용자", default=True),
    st.Page("admin_page.py", title="운영자: 데이터 갱신"),
]
st.navigation(pages, position="top").run()
