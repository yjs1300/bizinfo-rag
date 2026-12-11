# 지원사업 공고 검색·질의응답 RAG — 데이터 파이프라인

AI 데이터 실무 기말 프로젝트(3인 팀) 중 **데이터 담당 파트** 코드입니다.
기업마당 지원사업 공고를 API로 모아 MariaDB에 넣고, 검색·답변(RAG)에 쓸 수 있도록 정리 → 조각(청크) → 벡터(임베딩)까지 만듭니다.

- 주 사용자: 소상공인·중소기업 대표 — "우리 회사가 지금 신청할 수 있는 지원사업은?"
- 원칙: **수치·필터는 SQL**(신청기간·지역·분야), **의미 검색과 설명은 RAG·LLM**
- 팀원용 데이터 설명: [`docs/데이터_사양서.md`](docs/데이터_사양서.md) · 처리 중 발견한 문제와 조치: [`docs/조치기록.md`](docs/조치기록.md)

## 👋 팀원(검색·답변 담당)은 여기만 보세요

이 ZIP에는 **임베딩까지 끝난 DB(덤프)** 가 들어 있습니다. 데이터를 새로 수집·변환할 필요 없이, 아래 4단계로 DB를 넣으면 바로 검색을 만들 수 있습니다.
(아래쪽 "데이터 담당용 실행 방법"은 **실행하지 마세요**. API 키가 필요하고 한 시간 넘게 걸리며 다른 데이터가 만들어집니다.)

**준비물**: Docker Desktop, Python 3.11, 디스크 여유 약 5GB(임베딩 모델 2.3GB 포함)

```bash
# 1) 비밀번호 파일 만들기: 복사한 뒤 .env를 열어 DB_ROOT_PASSWORD, DB_PASSWORD에 아무 값이나 정해 적기
#    (BIZINFO_API_KEY는 비워 둬도 됩니다. DB를 띄우기 전에 꼭 먼저 해야 합니다)
cp .env.example .env

# 2) DB 띄우기: MariaDB 11.8 컨테이너 project1-db, 포트 127.0.0.1:3380, DB 이름 support_rag
docker compose up -d

# 3) 덤프 넣기(10초 이내). 처음 띄운 직후 오류가 나면 10초 뒤 다시 실행하세요(DB가 아직 준비 중)
gunzip -c share/support_rag_share_20261211.sql.gz | docker exec -i project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag'

# 4) 파이썬 환경
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**잘 들어갔는지 확인**

```bash
# 10820이 나오면 성공
docker exec project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag -e "SELECT COUNT(*) FROM chunk_embeddings"'

# 의미 검색 시험(첫 실행 때 임베딩 모델 2.3GB를 자동으로 내려받습니다)
python search_test.py "마을기업 지정 요건"
```

**꼭 지켜 주세요**

| 규칙 | 이유 |
| --- | --- |
| 질문 임베딩은 `embedding.py`의 `embed_query(text)`만 사용 | 조각을 만든 모델·설정과 같아야 거리 비교가 맞습니다 |
| 검색에 `WHERE a.is_active = 1` | 마감일이 지난 공고를 뺍니다 |
| 지역 필터는 `region IN ('경북', '전국')`처럼 **전국 포함** | 전국 공고는 어느 지역 기업이든 신청할 수 있습니다 |
| 결과는 **공고별로 묶어서** 보여 주기 | 첨부가 큰 공고(조각 수백~1,600개)가 상위를 독차지할 수 있습니다 |

표·칸 설명, SQL·검색 예시, 데이터 한계는 [`docs/데이터_사양서.md`](docs/데이터_사양서.md)에 있습니다.
자주 생기는 문제: 포트 3380을 이미 쓰는 프로그램이 있으면 `compose.yaml`의 `3380`을 다른 번호로 바꾸고 `.env`에 `DB_PORT=바꾼번호`를 추가하세요.

---

## 파이프라인

```
기업마당 API ─▶ ① 수집 ─▶ ② 적재 ─▶ ③ 공고문 변환 ─▶ ④ 정규화 ─▶ ⑤ 청킹 ─▶ ⑥ 임베딩 ─▶ 공유 덤프
               CSV·JSON   MariaDB    PDF·HWPX·ZIP→MD 날짜·지역·변경   조각 11,720  KURE-v1 1024
```

| 단계 | 파일 | 하는 일 | 결과(2026-12-10) |
| --- | --- | --- | --- |
| ① 수집 | `collect_bizinfo.py` | API에서 공고·첨부 목록 수집 → `data/runs/<시각>/` | 공고 1,000, 첨부 2,101 |
| ② 적재 | `load_bizinfo.py`, `schema.sql` | CSV → `announcements`, `documents` (ID 기준 덮어쓰기) | |
| ③ 변환 | `process_documents.py` | 공고문·첨부 PDF·HWPX·엑셀·ZIP → Markdown(docling, hwpx-tomd) | 공유 범위 100건의 첨부 235개 중 233개 성공 |
| 범위 | `set_scope.py`, `schema_v5_scope.sql` | 공유할 공고 100건 표시(`in_scope`) | 100건 |
| ④ 정규화 | `normalize_announcements.py`, `schema_v2_normalize.sql` | 신청기간→날짜·종류, 지역→1:N 표, 변경공고 표시, 사업개요 HTML→글자, 마감 표시 | 기간 7종 미분류 0, 지역 1,081행 |
| ⑤ 청킹 | `chunk_documents.py`, `schema_v3_chunks.sql` | 섹션 단위 약 1,000자 조각 + 머리표, 사업개요는 공고당 1조각 | 11,720조각(DB 전체) |
| ⑥ 임베딩 | `embedding.py`, `embed_chunks.py`, `schema_v4_embeddings.sql` | KURE-v1 벡터(로컬, Mac GPU), 바뀐 조각만 다시 | 11,720개(12/11 추가분 9,631개 8분 24초), 비용 0원 |
| 갱신 버튼 | `update_all.py` | ①~⑥을 최신 12건 기준으로 한 번에 실행, 신규·변경·마감 요약 | |
| 공유 | `export_share.py` | 공유 범위 100건의 5개 표 덤프 → `share/` (+ `manifest.json`) | 47.4MB |

확인·보기용: `check_bizinfo.sql`, `check_normalize.sql`, `check_chunks.sql`, `preview_chunks.py`(HTML 미리보기), `search_test.py`(의미 검색 시험)

## 데이터 담당용 실행 방법 (팀원은 실행하지 마세요)

데이터를 처음부터 다시 만들거나 갱신할 때 쓰는 순서입니다. 기업마당 API 키가 필요합니다.

```bash
# 준비: .env 파일(DB_ROOT_PASSWORD, DB_PASSWORD, BIZINFO_API_KEY)을 먼저 만든 뒤 DB를 띄웁니다
cp .env.example .env
docker compose up -d                        # MariaDB 11.8 (포트 127.0.0.1:3380)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 처음 한 번: 전체 구축
python collect_bizinfo.py --limit 1000
python load_bizinfo.py --run-dir data/runs/<수집폴더>
python process_documents.py --limit 100
python set_scope.py                         # 공유할 공고 100건 표시
python process_documents.py --scope --limit 100   # 그 100건의 첨부 전체 변환(100개씩, 남으면 다시 실행)
python normalize_announcements.py           # 각 단계는 --dry-run으로 먼저 숫자 확인 가능
python chunk_documents.py
python embed_chunks.py

# 이후: 갱신 버튼(최신 12건)
python update_all.py

# 팀 공유 덤프 만들기
python export_share.py
```

모든 단계는 **다시 실행해도 안전**합니다(ID 기준 덮어쓰기, 트랜잭션, 지문 비교로 바뀐 것만 처리).

## 폴더

| 경로 | 내용 | Git |
| --- | --- | --- |
| `*.py`, `*.sql` | 코드 | 올림 |
| `docs/` | 사양서, 조치기록 | 올림 |
| `share/` | 팀 공유 덤프 | 용량이 크므로 Git 대신 파일로 전달 권장 |
| `data/` | 수집 원본·첨부 파일·변환본·실행 기록·미리보기 | 올리지 않음(.gitignore) |
| `.env` | 비밀번호·API 키 | **절대 올리지 않음**(.gitignore) |

## 사용한 외부 도구와 출처

| 도구 | 용도 | 라이선스·출처 |
| --- | --- | --- |
| 기업마당 지원사업정보 API | 공고 데이터 | bizinfo.go.kr (인증키 필요) |
| MariaDB 11.8 | RDB + VECTOR 검색 | GPL |
| docling | PDF → Markdown | MIT, docling-project |
| hwpx-tomd | HWPX → Markdown | PyPI `hwpx-tomd` |
| sentence-transformers | 임베딩 실행 | Apache-2.0 |
| KURE-v1 (`nlpai-lab/KURE-v1`) | 한국어 임베딩 모델 | MIT, 고려대 NLP&AI 연구실 |

코드 출처 구분(수업 코드 기반 / 직접 작성 / 외부 오픈소스)은 제출 전에 작성자가 확인해 채웁니다.

| 파일 | 출처 구분 |
| --- | --- |
| `collect_bizinfo.py`, `load_bizinfo.py`, `process_documents.py` | (확인 필요) |
| `normalize_announcements.py`, `chunk_documents.py`, `embedding.py`, `embed_chunks.py`, `update_all.py`, `export_share.py`, `preview_chunks.py`, `search_test.py`, `*.sql` | (확인 필요) |
