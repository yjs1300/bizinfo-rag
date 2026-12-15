# UI 연동 메모 (UI 담당 전달용)

`ui/` 코드와 실제 `rag_service` API의 차이를 정리했다. UI 2차본(2026-12-14)을 넣으면서 아래 항목을 모두 반영했다. 앞으로 화면을 고칠 때 참고한다. API 상세는 `rag_service/docs/설계서.md` 7장 또는 실행 중인 서버의 `/docs`를 본다.

| # | 항목 | 실제 API | UI에서 할 일 |
|---|---|---|---|
| 1 | 공고 ID 이름 | `announcement_id` (citations, notices, 상세 경로) | `notice_id`를 쓰는 곳을 모두 `announcement_id`로 바꾼다 |
| 2 | 요청 필드 | `POST /api/ask`는 `question`, `session_id`만 받는다. `profile`, `focus_notice_id`는 무시된다 | 보내도 동작에 영향이 없다. 기능이 필요하면 별도 협의 |
| 3 | 없는 API | `GET /api/notices?kind=`, `/api/stats`, `/api/admin/*`는 없다. 있는 것은 `POST /api/ask`, `GET /api/notices/{announcement_id}`, `GET /api/lineage/{chunk_id}` 3개 | 해당 화면 호출을 제거하거나 협의 |
| 4 | 계보 화면 | `GET /api/lineage/{chunk_id}`의 `qdrant`에 포인트 ID와 payload가 온다. Qdrant에 적재되지 않은 청크만 `null`이다. 사업개요 청크는 `rdb.documents`가 `null` | 계보 화면을 새로 만들고 `qdrant: null`, `documents: null`을 처리한다 |
| 5 | 상세 본문 | 상세 호출에 `chunk_ids`(쉼표 구분, 답변 `citations`의 `chunk_id`)를 넘겨야 근거 청크 본문(`body`)이 나온다 | 상세를 열 때 `?chunk_ids=...`를 붙인다 |
| 6 | 상세 필드 이름 | 원문 링크는 `url`이 아니라 `source_url`. 상세 응답에는 `d_day`가 없다(`status`, `apply_end`만 있다) | 필드 이름을 바꾸고 D-day는 `apply_end`로 계산하거나 목록 카드 값을 쓴다 |
| 7 | null 가능 필드 | `agency`, `category`, `field`, `page_no`, `apply_end`, `d_day`는 `null`일 수 있다 | `esc(None)`, `"~None"` 표시, 마감임박순 정렬의 `None` 비교 `TypeError`를 막는다 |
| 8 | 출처 개수 | `citations`는 인용된 공고당 1건(가장 가까운 청크). 같은 `n`이 둘 나오지 않는다 | `n`을 위젯 key로 써도 된다. 참조 공고 수는 `len(citations)`와 같다 |
| 9 | 오류 응답 | `answer_type: error`일 때 `notices`는 빈 목록이고 `error_message`에 안내가 있다(HTTP 200) | `answer_type`을 보고 오류 안내를 그린다 |
| 10 | 타임아웃 | 로컬 Qwen은 수 초~수십 초, Docker(CPU)는 약 5분 43초까지 걸렸다 | 답변 대기 한도를 `ASK_TIMEOUT_SEC` 600초로 둔다 |
| 11 | 백엔드 주소 | 컨테이너 안에서는 `http://rag_service:8000`이어야 한다(`127.0.0.1`은 UI 컨테이너 자신) | `BASE_URL`을 환경 변수로 받게 하고 compose `ui`에 설정한다. `depends_on: rag_service`가 필요한지 확인 필요 |
| 12 | 상태 값 | `status`는 `open` 또는 `soon`만 있다(마감된 공고는 검색에서 제외). `no_answer`에는 `reason` 필드가 없다 | 다른 상태 값·`reason` 표시를 제거한다 |

참고

- `answer`는 "- "로 시작하지 않는 줄 전체(요약과 끝 안내), `answer_lines`는 "- " 줄이다. 둘 다 `[n]` 표기를 포함할 수 있다.
- `d_day`는 `"D-3"` 형태의 문자열이고 마감일이 없으면 `null`이다.
