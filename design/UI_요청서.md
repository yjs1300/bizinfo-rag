# UI 수정 요청: 교수님 1차 리뷰 반영

| 항목 | 내용 |
|---|---|
| 받는 사람 | UI 담당 |
| 날짜 | 2026-12-11 |
| 대상 | `UI 구현_Python` (Streamlit) |

## 배경

교수님 1차 리뷰(12/9)에 따라 프로젝트 범위를 줄입니다. 화면은 **C2 결과·답변 화면 하나**를 기준으로 하고, 공고 상세는 오른쪽 패널로 엽니다.

---

## 1. 요청 사항

| 구분 | 항목 | 내용 |
|---|---|---|
| 제거 | 회사 조건 | 조건 선택(지역·업종·업력·규모), 조건 태그, "지역 빼고 다시 찾기". 조건은 질문 문장에 쓰게 한다 |
| 제거 | 운영자 탭 | C4 데이터 갱신 화면과 상단 메뉴 |
| 제거 | 관련 공고 정렬 | 관련도순 / 마감임박순 |
| 제거 | 데이터 기준 시각 | 화면 오른쪽 위 표시와 `GET /api/stats` |
| 제거 | 실패 안내 | 실패 상황별 안내 화면. 단, "근거 없음" 답변 표시는 유지한다 |
| 제거 (제안) | 공고 둘러보기 탭, 좋아요/싫어요 | 범위 밖 |
| 유지 | 이어서 질문 | 그대로 |
| 유지 | 답변 · 출처 번호 · 출처 목록 · 관련 공고 목록 | 그대로 |
| 유지 | 근거 없음 | 데이터에 답이 없으면 "근거 없음"으로 표시하고 지어내지 않는다 |
| 유지 | 응답 시간 · 참조 공고 수 | 그대로 |
| 유지 | 공고 상세 (바로가기) | 출처의 "원문 보기"로 오른쪽 패널에 연다. 근거 문단 강조, 기업마당 원문 링크 |
| 추가 | 계보 펼치기 | 2장 참고 |
| 보류 | 숫자 답변 | 팀 결정 후 알림 |

---

## 2. 계보 펼치기

### 무엇인가

답변 하나가 어떤 데이터에서 나왔는지 거꾸로 따라가 보여 주는 펼침 영역이다. 공고 상세 안에 둔다.

```
답변 [1]
 └ 참조 공고: 공고ID · 공고명
    └ Qdrant 청크: chunk_id · 섹션
       └ RDB 원본 행: document_chunks / documents / announcements 주요 칼럼
```

### 왜 필요한가

챗봇 화면만으로는 다른 RAG 데모와 구별되지 않는다. RDB에서 출발한 데이터가 답변까지 끊기지 않고 이어진다는 것을 한 번에 보여 주는 장치다.

### 출처

임성열 교수 1차 리뷰 의견(12/9) 6번 "데모는 데이터 계보를 보여 주세요". 질문 하나에 대해 "답변 → 참조 공고 → Qdrant 청크 → RDB 원본 행"을 거꾸로 따라가 보여 주면, RDB에서 출발한 파이프라인이 끝까지 연결되었다는 것이 증명된다는 의견이다.

### 데이터

`GET /api/lineage/{chunk_id}`로 받는다(3장). 서버가 준비되기 전에는 mock으로 화면을 먼저 만든다.

---

## 3. API 목록과 입출력

| API | 용도 | 현재 UI 구현 대비 |
|---|---|---|
| `POST /api/ask` | 질문 → 답변, 출처, 관련 공고 | `profile`(조건) 제거, 숫자 답변(`sql`) 보류 |
| `GET /api/notices/{announcement_id}` | 공고 상세 (바로가기) | 본문을 근거 청크와 그 앞뒤로 제한 |
| `GET /api/lineage/{chunk_id}` | 계보 펼치기 | 새로 추가 |
| `GET /api/stats`, `GET /api/notices?kind=`, `/api/admin/*` | 데이터 기준 시각, 공고 둘러보기, 운영자 | 제거 |

- 공고 ID 이름은 DB 칼럼에 맞춰 `notice_id`를 `announcement_id`로 바꾼다.

### 3.1 `POST /api/ask`

입력:

```json
{ "question": "업력 2년, 연 매출 5억인데 신청할 수 있는 사업 있어?", "session_id": "uuid" }
```

출력:

```json
{
  "answer_type": "rag | no_answer | error",
  "answer": "관련 공고는 2건입니다.",
  "answer_lines": ["○○ 지원사업: … 대상은 업력 7년 이내 소상공인입니다. [1]"],
  "citations": [
    { "n": 1, "announcement_id": "PBLN_…", "chunk_id": "…", "title": "…", "agency": "…",
      "field": "지원대상(섹션 제목)", "snippet": "근거 문장 일부", "page_no": 3 }
  ],
  "notices": [
    { "announcement_id": "PBLN_…", "title": "…", "agency": "…", "category": "…",
      "status": "open | soon", "d_day": "D-12", "apply_end": "2026-12-31", "cited_n": 1 }
  ],
  "latency_ms": 2400,
  "error_message": null
}
```

- `answer_type`이 `no_answer`면 근거 없음 표시를 한다.
- 마감 공고는 검색에서 빠지므로 `status`는 `open`(접수중), `soon`(마감임박)만 온다.
- `session_id`는 이어서 질문에 쓴다. 서버가 앞 대화를 어떻게 이어받을지는 팀이 정한다.

### 3.2 `GET /api/notices/{announcement_id}?chunk_ids=a,b`

입력: 공고 ID와 근거 청크 ID 목록

출력: 공고 정보와 본문(근거 청크와 그 앞뒤 청크만)

```json
{
  "announcement_id": "PBLN_…", "title": "…", "agency": "…",
  "apply_start": "2026-12-01", "apply_end": "2026-12-31", "status": "open",
  "target_text": "…", "regions": ["서울", "전국"], "category": "…", "source_url": "https://…",
  "body": [ { "chunk_id": "…", "seq": 12, "section_title": "…", "text": "…", "is_evidence": true } ]
}
```

- 실제 데이터는 공고 하나에 청크가 수백~1,600개라 본문 전체를 보여 주지 않는다.

### 3.3 `GET /api/lineage/{chunk_id}`

```json
{
  "announcement": { "announcement_id": "PBLN_…", "title": "…" },
  "qdrant": { "point_id": "uuid", "payload": { "announcement_id": "…", "chunk_id": "…", "section_title": "…", "is_active": true } },
  "rdb": {
    "document_chunks": { "chunk_id": "…", "document_id": "…", "seq": 12, "section_title": "…", "page_no": 3 },
    "documents": { "document_id": "…", "filename": "…", "role": "primary", "format": "pdf" },
    "announcements": { "announcement_id": "…", "title": "…", "organization": "…", "apply_end": "…", "is_active": 1 }
  }
}
```

- 검색이 Qdrant로 바뀌기 전까지 `qdrant`는 `null`이다. `null`이면 Qdrant 단계를 건너뛰고 "청크 → RDB 원본 행"만 보여 준다.

---

## 4. 데모 흐름 (제안)

| 장면 | 하는 일 | 보여 주는 것 |
|---|---|---|
| D1 | "업력 2년, 연 매출 5억인데 신청할 수 있는 사업 있어?" | 답변 + 출처 번호 + 관련 공고 목록 |
| D2 | 출처 [1]의 "원문 보기" | 공고 상세, 근거 문단 강조, 원문 바로가기 |
| D3 | 계보 펼치기 | 답변 → 참조 공고 → Qdrant 청크 → RDB 원본 행 |
| D4 | 이어서 "제출 서류는 뭐야?" | 앞 질문을 이어받은 답변 + 출처 |
| D5 | "내년 공고 예측해줘" | 근거 없음 표시 |

---

## 5. 회신 요청

가능 여부와 예상 완료일을 알려 주세요.
