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
        "keywords": ["온라인", "판로", "쇼핑몰", "판매", "입점", "상세페이지", "업력", "매출", "신청", "서류"],
        "summary": "온라인 쇼핑몰 입점과 상세페이지 제작을 지원합니다",
        "target_text": "업력 7년 이내 소상공인",
        "body": [
            {"chunk_id": "PBLN_000101#1", "field": "사업목적", "text": "소상공인의 온라인 판로 확대를 위해 온라인 쇼핑몰 입점과 상세페이지 제작을 지원합니다."},
            {"chunk_id": "PBLN_000101#2", "field": "지원대상", "text": "공고일 기준 업력 7년 이내 소상공인 (도소매업·제조업 포함)"},
            {"chunk_id": "PBLN_000101#3", "field": "지원내용", "text": "업체당 [지원 금액] 이내, 입점 수수료와 콘텐츠 제작비"},
            {"chunk_id": "PBLN_000101#4", "field": "제출서류", "text": "사업자등록증, 최근 1년 매출 증빙, 지원사업 신청서를 제출합니다."},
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
        "keywords": ["디지털", "전환", "바우처", "온라인", "판매", "도구", "솔루션", "업력", "매출", "신청"],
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

# API에서는 공고 ID 이름을 announcement_id 로 씁니다.
# 청크(chunk)는 공고 본문을 잘라 둔 문단입니다. seq 는 문단 순서입니다.
for _notice in NOTICES:
    _notice["announcement_id"] = _notice.pop("notice_id")
    for _i, _chunk in enumerate(_notice["body"], start=1):
        _chunk["seq"] = _i
        _chunk["section_title"] = _chunk.get("field", "")
        _chunk.setdefault("page_no", _i)

ANNOUNCEMENT_BY_ID = {n["announcement_id"]: n for n in NOTICES}


# ─────────────────────────────────────────────
# 2. 공고 상태 계산 (접수예정 / 접수중 / 마감임박 / 마감)
# ─────────────────────────────────────────────
def status_of(notice: dict) -> str:
    """신청 기간과 오늘 날짜를 비교해 상태를 돌려줍니다: upcoming / open / soon / closed"""
    if date.fromisoformat(notice["apply_start"]) > TODAY:
        return "upcoming"
    end = date.fromisoformat(notice["apply_end"])
    if end < TODAY:
        return "closed"
    if (end - TODAY).days <= 7:
        return "soon"
    return "open"


def d_day(notice: dict) -> str | None:
    """'D-5' 같은 남은 기간 표시. 마감된 공고는 '마감', 접수 전 공고는 None."""
    if status_of(notice) == "upcoming":
        return None
    end = date.fromisoformat(notice["apply_end"])
    left = (end - TODAY).days
    return "마감" if left < 0 else f"D-{left}"


def notice_card(notice: dict, cited_n=None, score=None) -> dict:
    """화면의 '공고 카드'에 필요한 항목만 뽑아서 돌려줍니다 (서버 응답의 notices[] 형식)."""
    return {
        "announcement_id": notice["announcement_id"],
        "title": notice["title"],
        "agency": notice["agency"],
        "category": notice["category"],
        "apply_start": notice["apply_start"],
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
    """질문 글자를 보고 답 종류를 나눕니다. MVP에서는 근거 답변과 근거 없음만 나눕니다."""
    q = question.replace(" ", "")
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


def _pick_chunk(notice: dict, question: str) -> dict:
    """질문과 가장 가까운 문단 하나를 고릅니다. 이어서 물은 '서류'는 제출서류 문단을 고릅니다."""
    if "서류" in question:
        found = next((c for c in notice["body"] if "서류" in c.get("section_title", "")), None)
        if found:
            return found
    return next((c for c in notice["body"] if c.get("section_title") in ("지원대상", "신청기간")), notice["body"][0])


def mock_ask(question: str, focus_announcement_id=None) -> dict:
    """가짜 POST /api/ask. 회사 조건은 질문 문장에 들어 있다고 보고, 따로 받지 않습니다."""
    if classify(question) == "no_answer":
        return {"answer_type": "no_answer", "reason": "out_of_scope",
                "answer": "보유한 공고에서 근거를 찾지 못했습니다. 공고에 없는 내용은 답변하지 않습니다.",
                "answer_lines": [], "citations": [], "notices": [], "latency_ms": 1200, "error_message": None}

    # 마감된 공고는 검색에서 빼니다.
    opened = [n for n in NOTICES if status_of(n) != "closed"]
    if focus_announcement_id and focus_announcement_id in ANNOUNCEMENT_BY_ID:
        ranked = [ANNOUNCEMENT_BY_ID[focus_announcement_id]]
    else:
        ranked = sorted(opened, key=lambda n: _score(n, question), reverse=True)

    picked = [n for n in ranked if focus_announcement_id or _score(n, question) >= 0.45][:2]
    if not picked:
        return {"answer_type": "no_answer", "reason": "no_match",
                "answer": "질문과 관련된 접수중 공고를 찾지 못했습니다.",
                "answer_lines": [], "citations": [], "notices": [], "latency_ms": 1500, "error_message": None}

    lines, citations = [], []
    for i, n in enumerate(picked, start=1):
        target = _pick_chunk(n, question)
        if "서류" in question:
            lines.append(f"{n['title']}: 제출 서류는 {target['text']} [{i}]")
        else:
            lines.append(f"{n['title']}: {n['summary']}. 대상은 {n['target_text']}이며, {n['apply_end']}에 마감됩니다. [{i}]")
        citations.append({
            "n": i, "announcement_id": n["announcement_id"], "chunk_id": target["chunk_id"],
            "title": n["title"], "agency": n["agency"], "field": target["section_title"],
            "snippet": target["text"], "page_no": target["page_no"], "score": _score(n, question),
        })
    cited_ids = {c["announcement_id"]: c["n"] for c in citations}
    shown = [n for n in ranked if focus_announcement_id or _score(n, question) >= 0.45][:4]
    return {"answer_type": "rag",
            "answer": f"질문과 관련된 접수중 공고는 {len(picked)}건입니다.",
            "answer_lines": lines,
            "citations": citations,
            "notices": [notice_card(n, cited_ids.get(n["announcement_id"])) for n in shown],
            "latency_ms": 2400, "error_message": None}


# ─────────────────────────────────────────────
# 5. 가짜 서버 응답: GET /api/notices/{id}
# ─────────────────────────────────────────────
def mock_get_notice(announcement_id: str, chunk_ids=None) -> dict:
    """가짜 GET /api/notices/{id}. 본문은 근거 문단과 그 앞뒤만 돌려줍니다."""
    n = ANNOUNCEMENT_BY_ID.get(announcement_id)
    if n is None:
        return {"error": "not_found"}
    evidence_ids = set(chunk_ids or [])
    if evidence_ids:
        seqs = {c["seq"] for c in n["body"] if c["chunk_id"] in evidence_ids}
        neighbor = set()
        for seq in seqs:
            neighbor.update({seq - 1, seq, seq + 1})
        shown = [c for c in n["body"] if c["seq"] in neighbor]
    else:
        shown = n["body"][:3]
    body = [{
        "chunk_id": c["chunk_id"], "seq": c["seq"], "section_title": c["section_title"],
        "text": c["text"], "is_evidence": c["chunk_id"] in evidence_ids,
    } for c in shown]
    return {
        "announcement_id": n["announcement_id"], "title": n["title"], "agency": n["agency"],
        "apply_start": n["apply_start"], "apply_end": n["apply_end"],
        "status": status_of(n), "d_day": d_day(n), "target_text": n["target_text"],
        "regions": n["regions"], "category": n["category"],
        "source_url": "https://www.bizinfo.go.kr", "body": body,
    }


def mock_get_lineage(chunk_id: str) -> dict:
    """가짜 GET /api/lineage/{chunk_id}. 답변 문단이 어느 표에서 왔는지 돌려줍니다."""
    for n in NOTICES:
        for c in n["body"]:
            if c["chunk_id"] != chunk_id:
                continue
            doc_id = f"DOC_{n['announcement_id']}"
            return {
                "announcement": {"announcement_id": n["announcement_id"], "title": n["title"]},
                "qdrant": {"point_id": f"pt-{chunk_id}", "payload": {
                    "announcement_id": n["announcement_id"], "chunk_id": chunk_id,
                    "section_title": c["section_title"], "is_active": True,
                }},
                "rdb": {
                    "document_chunks": {
                        "chunk_id": chunk_id, "document_id": doc_id, "seq": c["seq"],
                        "section_title": c["section_title"], "page_no": c["page_no"],
                    },
                    "documents": {"document_id": doc_id, "filename": f"{n['title']}.pdf", "role": "primary", "format": "pdf"},
                    "announcements": {
                        "announcement_id": n["announcement_id"], "title": n["title"],
                        "organization": n["agency"], "apply_end": n["apply_end"], "is_active": 1,
                    },
                },
            }
    return {"error": "not_found"}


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
