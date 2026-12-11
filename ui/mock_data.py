"""
mock_data.py  ─ 가짜(목업) 데이터와 가짜 서버 응답

서버(FastAPI)가 아직 없어도 화면을 만들고 시연할 수 있도록,
서버가 보내 줄 응답을 흉내 내는 파일입니다.

※ 공고명·기관·내용은 모두 화면 시안용 가상 데이터입니다.
※ 날짜는 '오늘'을 기준으로 계산하므로, 언제 실행해도
  접수중 / 마감임박 / 마감 공고가 골고루 보입니다.
"""

from datetime import date, datetime, timedelta

TODAY = date.today()


def _d(days: int) -> str:
    """오늘로부터 days일 뒤의 날짜를 '2026-12-31' 형태 문자열로 돌려줍니다."""
    return (TODAY + timedelta(days=days)).isoformat()


# ─────────────────────────────────────────────
# 1. 가상 공고 데이터
#    실제로는 DB(MariaDB 등)의 공고 테이블에 들어 있을 내용입니다.
#    body 는 공고 본문을 '문단(청크)' 단위로 나눈 것입니다.
#    chunk_id 가 있어야 "답변 근거가 된 문단"을 정확히 강조할 수 있습니다.
# ─────────────────────────────────────────────
NOTICES = [
    {
        "notice_id": "PBLN_000101",
        "title": "소상공인 온라인 판로 지원사업",
        "agency": "소상공인시장진흥공단",
        "category": "내수·판로",
        "regions": ["전국"],
        "targets": ["소상공인"],
        "max_years": 7,  # 업력 7년 이내
        "apply_start": _d(-15),
        "apply_end": _d(20),
        "keywords": ["온라인", "판로", "쇼핑몰", "판매", "입점", "상세페이지"],
        "summary": "온라인 쇼핑몰 입점과 상세페이지 제작을 지원합니다",
        "target_text": "업력 7년 이내 소상공인",
        "body": [
            {"chunk_id": "PBLN_000101#1", "field": "사업목적", "text": "소상공인의 온라인 판로 확대를 위해 온라인 쇼핑몰 입점과 상세페이지 제작을 지원합니다."},
            {"chunk_id": "PBLN_000101#2", "field": "지원대상", "text": "공고일 기준 업력 7년 이내 소상공인 (도소매업·제조업 포함)"},
            {"chunk_id": "PBLN_000101#3", "field": "지원내용", "text": "업체당 [지원 금액] 이내, 입점 수수료와 콘텐츠 제작비"},
        ],
    },
    {
        "notice_id": "PBLN_000205",
        "title": "디지털 전환 바우처 지원",
        "agency": "서울경제진흥원",
        "category": "디지털",
        "regions": ["서울"],
        "targets": ["소상공인", "소기업"],
        "max_years": None,
        "apply_start": _d(-10),
        "apply_end": _d(5),
        "keywords": ["디지털", "전환", "바우처", "온라인", "판매", "도구", "솔루션"],
        "summary": "온라인 판매 도구(쇼핑몰 솔루션, 주문 관리 등) 도입을 지원합니다",
        "target_text": "서울 소재 소상공인·소기업",
        "body": [
            {"chunk_id": "PBLN_000205#1", "field": "사업목적", "text": "서울 소재 소상공인의 온라인 판매 도구(쇼핑몰 솔루션, 주문 관리 등) 도입을 지원합니다."},
            {"chunk_id": "PBLN_000205#2", "field": "신청기간", "text": f"신청 기간: {_d(-10)} ~ {_d(5)} 18:00까지 온라인 접수"},
            {"chunk_id": "PBLN_000205#3", "field": "선정규모", "text": "선정 규모: [선정 업체 수]개사 내외"},
        ],
    },
    {
        "notice_id": "PBLN_000318",
        "title": "라이브커머스 콘텐츠 제작 지원",
        "agency": "서울신용보증재단",
        "category": "마케팅",
        "regions": ["서울"],
        "targets": ["소상공인", "소기업", "중기업"],
        "max_years": None,
        "apply_start": _d(-3),
        "apply_end": _d(38),
        "keywords": ["라이브커머스", "방송", "콘텐츠", "마케팅", "홍보", "온라인"],
        "summary": "라이브커머스 방송 기획과 콘텐츠 제작을 지원합니다",
        "target_text": "서울 소재 중소기업·소상공인",
        "body": [
            {"chunk_id": "PBLN_000318#1", "field": "사업목적", "text": "라이브커머스 방송 기획과 콘텐츠 제작을 지원합니다."},
            {"chunk_id": "PBLN_000318#2", "field": "지원대상", "text": "서울 소재 중소기업·소상공인"},
        ],
    },
    {
        "notice_id": "PBLN_000377",
        "title": "소상공인 경영개선 컨설팅 지원",
        "agency": "서울신용보증재단",
        "category": "경영",
        "regions": ["서울"],
        "targets": ["소상공인"],
        "max_years": None,
        "apply_start": _d(-14),
        "apply_end": _d(3),
        "keywords": ["경영", "컨설팅", "진단", "개선"],
        "summary": "경영 진단과 맞춤형 컨설팅을 지원합니다",
        "target_text": "서울 소재 소상공인",
        "body": [
            {"chunk_id": "PBLN_000377#1", "field": "사업목적", "text": "경영 진단과 맞춤형 컨설팅을 지원합니다."},
            {"chunk_id": "PBLN_000377#2", "field": "지원대상", "text": "서울 소재 소상공인"},
        ],
    },
    {
        "notice_id": "PBLN_000381",
        "title": "전통시장·골목상권 온라인 배송 지원",
        "agency": "소상공인시장진흥공단",
        "category": "내수·판로",
        "regions": ["전국"],
        "targets": ["소상공인"],
        "max_years": None,
        "apply_start": _d(-12),
        "apply_end": _d(7),
        "keywords": ["배송", "온라인", "전통시장", "골목상권", "택배"],
        "summary": "온라인 주문 상품의 배송비 일부를 지원합니다",
        "target_text": "전통시장·골목상권 소상공인",
        "body": [
            {"chunk_id": "PBLN_000381#1", "field": "사업목적", "text": "온라인 주문 상품의 배송비 일부를 지원합니다."},
            {"chunk_id": "PBLN_000381#2", "field": "지원대상", "text": "전통시장·골목상권 소상공인"},
        ],
    },
    {
        "notice_id": "PBLN_000421",
        "title": "청년 소상공인 오픈마켓 입점 지원",
        "agency": "경기도경제과학진흥원",
        "category": "내수·판로",
        "regions": ["경기"],
        "targets": ["소상공인"],
        "max_years": None,
        "apply_start": _d(0),
        "apply_end": _d(54),
        "keywords": ["청년", "오픈마켓", "입점", "온라인", "판매"],
        "summary": "오픈마켓 입점과 상품 등록을 지원합니다",
        "target_text": "대표자 만 39세 이하 소상공인",
        "is_new": True,
        "body": [
            {"chunk_id": "PBLN_000421#1", "field": "사업목적", "text": "오픈마켓 입점과 상품 등록을 지원합니다."},
            {"chunk_id": "PBLN_000421#2", "field": "지원대상", "text": "대표자 만 39세 이하 소상공인"},
        ],
    },
    {
        "notice_id": "PBLN_000433",
        "title": "수출 초보기업 해외 온라인몰 입점 지원",
        "agency": "중소벤처기업진흥공단",
        "category": "수출",
        "regions": ["전국"],
        "targets": ["소기업", "중기업"],
        "max_years": None,
        "apply_start": _d(0),
        "apply_end": _d(43),
        "keywords": ["수출", "해외", "온라인몰", "입점"],
        "summary": "해외 온라인몰 입점과 현지화 콘텐츠 제작을 지원합니다",
        "target_text": "수출 실적이 없거나 적은 중소기업",
        "is_new": True,
        "body": [
            {"chunk_id": "PBLN_000433#1", "field": "사업목적", "text": "해외 온라인몰 입점과 현지화 콘텐츠 제작을 지원합니다."},
            {"chunk_id": "PBLN_000433#2", "field": "지원대상", "text": "수출 초보 중소기업"},
        ],
    },
    {
        "notice_id": "PBLN_000090",
        "title": "온라인 쇼핑몰 입점 지원 (상반기)",
        "agency": "중소벤처기업부",
        "category": "내수·판로",
        "regions": ["전국"],
        "targets": ["소상공인", "소기업"],
        "max_years": None,
        "apply_start": _d(-40),
        "apply_end": _d(-8),
        "keywords": ["온라인", "쇼핑몰", "입점", "판매"],
        "summary": "온라인 쇼핑몰 입점을 지원합니다 (접수 마감)",
        "target_text": "중소기업·소상공인",
        "body": [
            {"chunk_id": "PBLN_000090#1", "field": "사업목적", "text": "온라인 쇼핑몰 입점을 지원하는 사업입니다. 접수가 마감되었습니다."},
        ],
    },
]

# 공고 ID로 빠르게 찾기 위한 사전(dict)
NOTICE_BY_ID = {n["notice_id"]: n for n in NOTICES}


# ─────────────────────────────────────────────
# 2. 공고 상태 계산 (접수중 / 마감임박 / 마감)
# ─────────────────────────────────────────────
def status_of(notice: dict) -> str:
    """마감일과 오늘 날짜를 비교해 상태를 돌려줍니다: open / soon / closed"""
    end = date.fromisoformat(notice["apply_end"])
    if end < TODAY:
        return "closed"
    if (end - TODAY).days <= 7:
        return "soon"
    return "open"


def d_day(notice: dict) -> str:
    """'D-5' 같은 남은 기간 표시. 마감된 공고는 '마감'."""
    end = date.fromisoformat(notice["apply_end"])
    left = (end - TODAY).days
    return "마감" if left < 0 else f"D-{left}"


def notice_card(notice: dict, cited_n=None, score=None) -> dict:
    """화면의 '공고 카드'에 필요한 항목만 뽑아서 돌려줍니다 (서버 응답의 notices[] 형식)."""
    return {
        "notice_id": notice["notice_id"],
        "title": notice["title"],
        "agency": notice["agency"],
        "category": notice["category"],
        "apply_end": notice["apply_end"],
        "status": status_of(notice),
        "d_day": d_day(notice),
        "cited_n": cited_n,
        "score": score,
    }


# ─────────────────────────────────────────────
# 3. 회사 조건(프로필)으로 공고 거르기
#    실제 서비스에서는 이 부분을 SQL의 WHERE 조건으로 처리합니다.
# ─────────────────────────────────────────────
YEARS_TO_NUM = {"예비창업": 0, "1년 미만": 0, "1~2년": 2, "3~7년": 7, "7년 초과": 99}


def match_profile(notice: dict, profile: dict) -> bool:
    region = profile.get("region", "전체")
    size = profile.get("size", "전체")
    years = profile.get("years", "전체")
    if region != "전체" and region not in notice["regions"] and "전국" not in notice["regions"]:
        return False
    if size != "전체" and size not in notice["targets"]:
        return False
    if years != "전체" and notice["max_years"] is not None and YEARS_TO_NUM.get(years, 0) > notice["max_years"]:
        return False
    return True


# ─────────────────────────────────────────────
# 4. 가짜 서버 응답: POST /api/ask
#    질문 종류를 간단한 규칙으로 구분합니다.
#    (실제 서버는 더 정교한 방법으로 구분합니다)
# ─────────────────────────────────────────────
def classify(question: str) -> str:
    q = question.replace(" ", "")
    if "오류테스트" in q:
        return "error"
    if any(w in q for w in ["몇건", "몇개", "건수", "개수", "몇곳", "합계"]):
        return "sql"
    if any(w in q for w in ["예측", "내년", "전망", "앞으로나올"]):
        return "no_answer"
    return "rag"


def _score(notice: dict, question: str) -> float:
    """질문에 공고 키워드가 얼마나 들어 있는지로 관련도를 대충 계산합니다.
    실제 서비스에서는 '의미 검색(벡터 검색) + 키워드 검색'으로 대체됩니다."""
    stop = {"지원", "지원사업", "사업", "소상공인", "중소기업"}  # 너무 흔해서 구분에 도움 안 되는 단어
    hits = sum(1 for k in notice["keywords"] if k in question)
    hits += sum(1 for w in notice["title"].split() if w in question and w not in stop)
    return round(min(0.95, 0.30 + 0.15 * hits), 2)


def mock_ask(question: str, profile: dict, focus_notice_id=None) -> dict:
    kind = classify(question)
    filtered = [n for n in NOTICES if match_profile(n, profile)]

    if kind == "error":
        # 오류 상황 흉내: 답변은 실패했지만 검색된 공고 목록은 함께 보낸다
        return {"answer_type": "error", "answer": "", "citations": [],
                "notices": [notice_card(n) for n in filtered[:4]], "aggregate": None, "latency_ms": 10000}

    if kind == "no_answer":
        return {"answer_type": "no_answer", "reason": "out_of_scope",
                "answer": "보유한 공고에서 근거를 찾지 못했습니다. 공고에 없는 내용은 답변하지 않습니다.",
                "citations": [], "notices": [], "aggregate": None, "latency_ms": 1200}

    if kind == "sql":
        # '이번 달 마감'처럼 숫자를 묻는 질문 → 공고 목록에서 직접 센다 (= SQL COUNT 역할)
        month_end = [n for n in filtered if status_of(n) != "closed"
                     and n["apply_end"][:7] == TODAY.isoformat()[:7]]
        conds = [f"마감일: {TODAY.isoformat()[:7]}월 중", "접수중 공고만"]
        if profile.get("region", "전체") != "전체":
            conds.append(f"지역: {profile['region']} + 전국")
        if profile.get("size", "전체") != "전체":
            conds.append(f"기업 규모: {profile['size']}")
        return {"answer_type": "sql", "answer": "",
                "citations": [],
                "notices": [notice_card(n) for n in sorted(month_end, key=lambda x: x["apply_end"])],
                "aggregate": {"label": f"{TODAY.month}월에 마감되는 접수중 공고", "value": len(month_end),
                              "unit": "건", "conditions": conds},
                "latency_ms": 640}

    # ── kind == "rag": 관련 공고를 찾아 근거와 함께 답한다 ──
    if not filtered:
        return {"answer_type": "no_answer", "reason": "no_match",
                "answer": "선택한 조건에 맞는 공고가 없습니다.",
                "citations": [], "notices": [], "aggregate": None, "latency_ms": 900}

    if focus_notice_id and focus_notice_id in NOTICE_BY_ID:
        ranked = [NOTICE_BY_ID[focus_notice_id]]
    else:
        ranked = sorted(filtered, key=lambda n: _score(n, question), reverse=True)

    open_ones = [n for n in ranked if status_of(n) != "closed"
                 and (focus_notice_id or _score(n, question) >= 0.45)][:2]
    closed_ones = [n for n in ranked if status_of(n) == "closed"]
    if not open_ones:
        return {"answer_type": "no_answer", "reason": "no_match",
                "answer": "질문과 관련된 접수중 공고를 찾지 못했습니다.",
                "citations": [], "notices": [notice_card(n) for n in ranked[:4]], "aggregate": None, "latency_ms": 1500}

    lines, citations = [], []
    for i, n in enumerate(open_ones, start=1):
        target_chunk = next((c for c in n["body"] if c["field"] in ("지원대상", "신청기간")), n["body"][0])
        lines.append(f"{n['title']}: {n['summary']}. 대상은 {n['target_text']}이며, {n['apply_end']}에 마감됩니다. [{i}]")
        citations.append({"n": i, "notice_id": n["notice_id"], "title": n["title"], "agency": n["agency"],
                          "chunk_id": target_chunk["chunk_id"], "field": target_chunk["field"],
                          "snippet": target_chunk["text"]})
    head = "선택한 조건에 맞는 관련 공고는 {}건입니다.".format(len(open_ones))
    note = ""
    if closed_ones and not focus_notice_id:
        note = f"참고: 검색 결과 중 「{closed_ones[0]['title']}」은(는) 접수가 마감되어 답변에서 제외했습니다."

    cited_ids = {c["notice_id"]: c["n"] for c in citations}
    shown = ranked[:4]
    return {"answer_type": "rag",
            "answer": head, "answer_lines": lines, "note": note,
            "citations": citations,
            "notices": [notice_card(n, cited_ids.get(n["notice_id"]), _score(n, question)) for n in shown],
            "aggregate": None, "latency_ms": 2840}


# ─────────────────────────────────────────────
# 5. 가짜 서버 응답: GET /api/notices/{id}
# ─────────────────────────────────────────────
def mock_get_notice(notice_id: str) -> dict:
    n = NOTICE_BY_ID.get(notice_id)
    if n is None:
        return {"error": "not_found"}
    return {**n, "status": status_of(n), "d_day": d_day(n),
            "url": "https://www.bizinfo.go.kr"}


# ─────────────────────────────────────────────
# 6. 가짜 서버 응답: 운영자 갱신 (POST /api/admin/refresh, GET /api/admin/refresh-log)
# ─────────────────────────────────────────────
REFRESH_LOG = [
    {"실행 시각 (KST)": (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "신규": 4, "변경": 1, "마감": 2, "실패": 0, "소요 시간": "38초", "결과": "완료"},
    {"실행 시각 (KST)": (datetime.now() - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M"), "신규": 2, "변경": 3, "마감": 6, "실패": 0, "소요 시간": "35초", "결과": "완료"},
    {"실행 시각 (KST)": (datetime.now() - timedelta(hours=27)).strftime("%Y-%m-%d %H:%M"), "신규": 5, "변경": 0, "마감": 1, "실패": 0, "소요 시간": "40초", "결과": "완료"},
]


def mock_run_refresh() -> dict:
    result = {"new": 3, "updated": 2, "closed": 5,
              "failed": [{"notice_id": "PBLN_000412", "reason": "본문을 가져오지 못했습니다"}],
              "changes": [{"notice_id": "PBLN_000205", "field": "신청 마감일", "before": _d(5), "after": _d(12)}],
              "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M")}
    REFRESH_LOG.insert(0, {"실행 시각 (KST)": result["finished_at"], "신규": 3, "변경": 2, "마감": 5, "실패": 1,
                           "소요 시간": "42초", "결과": "일부 실패"})
    return result


def mock_get_refresh_log() -> list:
    return REFRESH_LOG[:10]


def mock_stats() -> dict:
    return {"total": 1248, "open": 318,
            "last_refresh": REFRESH_LOG[0]["실행 시각 (KST)"] if REFRESH_LOG else "-"}
