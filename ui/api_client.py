"""
api_client.py  ─ 화면과 서버(FastAPI) 사이의 '연결 창구'

화면 코드는 서버와 직접 통신하지 않고 이 파일의 함수만 부릅니다.
그래서 서버가 바뀌어도 이 파일만 고치면 됩니다.

환경 변수로 동작을 고릅니다. 코드는 고치지 않아도 됩니다.
  USE_MOCK=true (기본) → mock_data.py 의 가짜 응답을 사용 (서버 없이 화면 개발·시연)
  USE_MOCK=false       → 실제 서버(BASE_URL)에 요청을 보냄
  BASE_URL             → 서버 주소 (기본 http://localhost:8000)

MVP에서 화면이 쓰는 주소:
  POST /api/ask
  GET  /api/notices/{announcement_id}
  GET  /api/lineage/{chunk_id}
"""

import os
import time

import requests

import mock_data

# ── 설정값 ───────────────────────────────────
USE_MOCK = os.getenv("USE_MOCK", "true").strip().lower() != "false"
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
TIMEOUT_SEC = 15                      # 조회 응답을 기다리는 최대 시간(초)
ASK_TIMEOUT_SEC = 600                 # 답변을 기다리는 최대 시간(초). Docker(CPU)에서 5분 넘게 걸린 적이 있다


def _error(message: str) -> dict:
    """서버 호출이 실패했을 때 화면이 이해할 수 있는 형태로 돌려줍니다.
    예외를 그대로 던지면 화면이 멈추므로, 항상 이 형태로 바꿔서 돌려줍니다."""
    return {"answer_type": "error", "answer": "", "citations": [], "notices": [],
            "aggregate": None, "error_message": message}


# ── 1. 질문하기: POST /api/ask ────────────────
def ask(question: str, session_id: str, focus_announcement_id=None) -> dict:
    """
    질문을 서버에 보내고 답변을 받습니다.
    회사 조건은 질문 문장에 들어 있으므로 따로 보내지 않습니다.
    이어서 질문할 때는 session_id 로 같은 대화를 표시합니다.
    focus_announcement_id 는 가짜 데이터에서 직전 공고를 이어 받을 때만 씁니다.
    실제 서버에는 질문과 session_id 만 보냅니다.

    돌려주는 값(dict)의 주요 항목:
      answer_type : "rag"(공고 근거 답변) / "no_answer"(답 없음) / "error"
      answer      : 답변 문장
      citations   : 출처 목록 [{n, announcement_id, chunk_id, field, snippet, ...}]
      notices     : 오른쪽 '관련 공고' 목록
    """
    if USE_MOCK:
        time.sleep(0.8)  # 실제처럼 잠깐 기다리는 효과
        return mock_data.mock_ask(question, focus_announcement_id)
    try:
        res = requests.post(f"{BASE_URL}/api/ask",
                            json={"question": question, "session_id": session_id},
                            timeout=ASK_TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except requests.Timeout:
        return _error("서버 응답 시간이 초과되었습니다.")
    except Exception as e:  # 연결 실패, 서버 오류 등
        return _error(f"서버와 통신하지 못했습니다: {e}")


# ── 2. 공고 상세: GET /api/notices/{announcement_id}?chunk_ids=a,b ──
def get_notice(announcement_id: str, chunk_ids=None) -> dict:
    """근거가 된 문단 ID를 함께 보내면, 서버는 그 문단과 앞뒤만 돌려줍니다."""
    if USE_MOCK:
        return mock_data.mock_get_notice(announcement_id, chunk_ids)
    try:
        params = {}
        if chunk_ids:
            params["chunk_ids"] = ",".join(chunk_ids)
        res = requests.get(f"{BASE_URL}/api/notices/{announcement_id}", params=params, timeout=TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except Exception as e:
        return {"error": str(e)}


# ── 2-1. 데이터 계보: GET /api/lineage/{chunk_id} ──
def get_lineage(chunk_id: str) -> dict:
    """답변에 쓴 문단이 검색 저장소와 원래 표에서 어느 행인지 받아 옵니다."""
    if USE_MOCK:
        return mock_data.mock_get_lineage(chunk_id)
    try:
        res = requests.get(f"{BASE_URL}/api/lineage/{chunk_id}", timeout=TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except Exception as e:
        return {"error": str(e)}


# ── 3. 운영자: 갱신 실행 / 이력 / 현황 ──────────
def run_refresh() -> dict:
    if USE_MOCK:
        return mock_data.mock_run_refresh()
    try:
        res = requests.post(f"{BASE_URL}/api/admin/refresh", timeout=300)
        res.raise_for_status()
        return res.json()
    except Exception as e:
        return {"error": str(e)}


def get_refresh_log() -> list:
    if USE_MOCK:
        return mock_data.mock_get_refresh_log()
    try:
        res = requests.get(f"{BASE_URL}/api/admin/refresh-log", timeout=TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except Exception:
        return []


def get_stats() -> dict:
    if USE_MOCK:
        return mock_data.mock_stats()
    try:
        res = requests.get(f"{BASE_URL}/api/admin/stats", timeout=TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except Exception:
        return {"total": "-", "open": "-", "last_refresh": "-"}


# ── 4. 화면 첫 페이지용: 마감 임박 / 새 공고 목록 ──
def home_notices(kind: str) -> list:
    """kind = "soon"(마감 임박) 또는 "new"(새로 올라온 공고)
    실제 서버에서는 SQL 조회(마감일 7일 이내 / 최근 등록)로 만들 목록입니다."""
    if USE_MOCK:
        if kind == "soon":
            items = [n for n in mock_data.NOTICES if mock_data.status_of(n) == "soon"]
            items.sort(key=lambda n: n["apply_end"])
        else:
            items = [n for n in mock_data.NOTICES if n.get("is_new")] + \
                    [n for n in mock_data.NOTICES if n["announcement_id"] == "PBLN_000318"]
        return [mock_data.notice_card(n) for n in items[:3]]
    try:
        res = requests.get(f"{BASE_URL}/api/notices", params={"kind": kind, "limit": 3}, timeout=TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except Exception:
        return []
