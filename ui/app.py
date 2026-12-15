"""
app.py  ─ 프로그램 시작 파일

실행 방법 (터미널):  streamlit run app.py

MVP는 결과·답변 화면 하나입니다. 공고 상세는 오른쪽 패널로 엽니다.
"""

import streamlit as st

import ui_parts as ui
import user_page

st.set_page_config(page_title="지원사업 찾기 도우미", layout="wide")
ui.apply_css()
user_page.main()
