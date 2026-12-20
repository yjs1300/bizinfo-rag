# bizinfo-rag

지원사업 공고를 질문 한 번으로 찾고, 답변의 근거를 공고 원문 문단까지 확인할 수 있게 만든 RAG 서비스입니다. AI 데이터 실무 기말 프로젝트입니다.

- 데이터: 기업마당 지원사업 공고 100건과 첨부 공고문 235개
- 기능
  - S1 요약 답변과 관련 공고: 일상 문장으로 물으면 첨부 공고문 속 조건까지 찾아 항목별로 답하고, 관련 공고를 함께 보여 줍니다.
  - S2 답변 근거 표시: 답변 문장마다 출처 번호 [n]을 달고, 원문 보기에서 근거 문단과 DB 원본 행(계보)까지 보여 줍니다. 근거가 없으면 "근거 없음"으로 답합니다.
- 팀: 윤지수(검색·답변), 송민규(데이터), 한준희(UI)

## 문서

| 문서 | 내용 |
|---|---|
| `design/설계개요.md` | 범위, 아키텍처, 데이터 흐름, 화면, 추적표, 일정과 역할 |
| `rag_service/docs/설계서.md` | RAG API 설계(검색, 공고별 묶기, 프롬프트, 출처 복원, 설정) |
| `data_pipeline/docs/데이터_사양서.md` | 표와 칼럼 설명, SQL·검색 예시, 데이터 한계 |
| `evaluation/report.md` | 평가 질문, 질문별 결과, 판정 |

기획서(발표 자료)는 제출 ZIP의 `1_Document/`에 따로 넣습니다.

## 폴더

| 폴더 | 내용 |
|---|---|
| `data_pipeline/` | 수집 → 원본 정리 → 첨부 변환 → 청킹 → 임베딩. DDL과 점검 SQL 포함 |
| `rag_service/` | RAG API(FastAPI, LangGraph), Qdrant 적재 스크립트, 테스트 |
| `ui/` | Streamlit 화면 |
| `evaluation/` | 시연 시나리오 10건 평가 스크립트와 결과 |
| `design/` | 설계 개요와 화면 이미지 |

## 구성

```
기업마당 API → MariaDB(원본) → 청킹·임베딩(KURE-v1) → Qdrant(벡터 검색)
                    ↑ 원본 조회(SQL)                        ↑ 검색·마감 필터
화면(Streamlit) → RAG API(FastAPI·LangGraph) → LLM(gpt-4o-mini)
```

- 신청기간을 날짜로 바꾸고 지역을 별도 표로 나누는 원본 정리와, 출처를 누를 때의 원본 조회는 SQL이 맡습니다.
- 의미 검색과 공고별 묶기는 RAG, 답변 문장은 LLM이 맡습니다.
- 원본은 MariaDB에 둡니다. Qdrant는 MariaDB에서 언제든 다시 만들 수 있습니다.

## 실행 방법

저장소 루트에서 실행합니다. Docker Desktop과 [uv](https://docs.astral.sh/uv/)가 필요합니다. 임베딩 모델(KURE-v1, 약 2.3GB)은 처음 실행할 때 자동으로 내려받습니다.

### 1. 환경 파일

```bash
cp .env.example .env
ln -s ../.env data_pipeline/.env
```

`.env`에 다음 값을 적습니다.

| 값 | 설명 |
|---|---|
| `DB_ROOT_PASSWORD`, `DB_PASSWORD` | MariaDB 비밀번호. 아무 값이나 정합니다 |
| `LLM_PROVIDER` | `openai`(평가와 시연에 사용) 또는 `qwen`(로컬 Qwen2.5-1.5B, 키 불필요) |
| `OPENAI_API_KEY` | `LLM_PROVIDER=openai`일 때만 필요 |
| `BIZINFO_API_KEY` | 데이터를 새로 수집할 때만 필요 |

`data_pipeline` 스크립트는 자기 폴더의 `.env`만 읽기 때문에 링크를 만듭니다.

### 2. Python 환경

```bash
uv sync --all-groups
```

Python 3.11이 없으면 uv가 받아 옵니다. 실행할 때는 `uv run`을 붙입니다.

### 3. DB 띄우고 데이터 넣기

```bash
docker compose up -d mariadb qdrant
```

```bash
gunzip -c data_pipeline/share/support_rag_share_20261211.sql.gz | docker exec -i project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag'
```

처음 띄운 직후에 오류가 나면 DB가 준비 중인 것이니 10초 뒤 다시 실행합니다. 아래 명령의 결과가 `10820`이면 정상입니다.

```bash
docker exec project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag -e "SELECT COUNT(*) FROM document_chunks"'
```

덤프(`data_pipeline/share/`)는 용량 때문에 git에 올리지 않습니다. 제출 ZIP의 `2_Code/`에는 함께 넣습니다.

### 4. Qdrant에 적재

```bash
PYTHONPATH=data_pipeline uv run python -m rag_service.index_qdrant
```

`적재 10820건`이 나오면 정상입니다. 여러 번 실행해도 결과가 같습니다.

### 5. 서비스 실행

Docker로 한 번에 띄웁니다.

```bash
docker compose up -d
```

- 화면: http://localhost:8501
- API 문서: http://localhost:8000/docs

코드를 고친 뒤에는 `docker compose up -d --build rag_service ui`로 다시 빌드합니다.

`LLM_PROVIDER=qwen`이면 Docker 안에서 CPU로 돌아 질문 1건에 몇 분이 걸립니다. 로컬 Qwen으로 시연할 때는 Mac GPU를 쓰도록 서버와 화면을 로컬에서 띄웁니다.

```bash
PYTHONPATH=data_pipeline uv run uvicorn rag_service.main:app --port 8000
```

```bash
cd ui && USE_MOCK=false uv run streamlit run app.py
```

Docker의 rag·ui 컨테이너가 같은 포트를 쓰고 있으면 먼저 `docker compose stop rag_service ui`를 실행합니다. 화면은 `ui` 폴더에서 실행해야 색상 설정(`ui/.streamlit/config.toml`)이 적용됩니다.

### 6. 테스트와 평가

```bash
PYTHONPATH=data_pipeline uv run pytest rag_service/tests ui/tests
```

```bash
uv run python -m evaluation.run_eval
```

평가는 DB, Qdrant, RAG 서버가 떠 있는 상태에서 실행합니다. `--with-gpt`를 붙이면 같은 질문을 자료 없이 GPT에 보낸 기준선도 함께 잽니다(API 사용료 발생).

## 데이터를 처음부터 다시 만들기

덤프를 쓰지 않고 수집부터 다시 할 때의 순서입니다. 기업마당 API 키가 필요하고, 첨부 변환과 임베딩에 한 시간 넘게 걸립니다. `data_pipeline` 폴더에서 실행합니다.

```bash
uv run python collect_bizinfo.py --limit 1000
uv run python load_bizinfo.py --run-dir data/runs/<수집 폴더>
uv run python process_documents.py --limit 100
uv run python set_scope.py
uv run python process_documents.py --scope --limit 100
uv run python normalize_announcements.py
uv run python chunk_documents.py
uv run python embed_chunks.py
```

| 단계 | 파일 | 하는 일 |
|---|---|---|
| 수집 | `collect_bizinfo.py` | API에서 공고와 첨부 목록을 받음 |
| 적재 | `load_bizinfo.py` | 받은 원본을 `announcements`, `documents`에 넣음 |
| 범위 | `set_scope.py` | 시연에 쓸 공고 100건 표시 |
| 첨부 변환 | `process_documents.py` | PDF·HWPX·엑셀·ZIP을 Markdown으로 변환(docling, hwpx-tomd) |
| 원본 정리 | `normalize_announcements.py` | 신청기간 → 시작·마감 날짜, 지역 → `announcement_regions`, 접수 중 표시 |
| 청킹 | `chunk_documents.py` | 섹션 제목 기준 최대 1,000자 문단, 겹침 100자, 첫 줄에 "공고명 \| 섹션" 머리표 |
| 임베딩 | `embed_chunks.py` | KURE-v1 1024차원 벡터. 내용이 바뀐 문단만 다시 만듦 |
| 갱신 | `update_all.py` | 최신 공고를 받아 위 단계를 한 번에 실행(증분 갱신) |

갱신한 뒤에는 4번(Qdrant 적재)을 다시 실행합니다. 모든 단계는 다시 실행해도 안전합니다(ID 기준 덮어쓰기, 내용 지문 비교).

## 제출 요건별 파일 위치

| 요건 | 위치 |
|---|---|
| DB 생성 스크립트(DDL) | `data_pipeline/schema.sql`, `schema_v2_normalize.sql` ~ `schema_v5_scope.sql` |
| 추출·점검 SQL | `data_pipeline/check_bizinfo.sql`, `check_normalize.sql`, `check_chunks.sql`. 원본 정리 SQL은 `normalize_announcements.py`, 원본 조회 SQL은 `rag_service/repository.py` |
| 변환 스크립트 | `data_pipeline/*.py`, Qdrant 적재는 `rag_service/index_qdrant.py` |
| 샘플 데이터 | `data_pipeline/share/support_rag_share_20261211.sql.gz` (제출 ZIP에 포함) |
| 평가 | `evaluation/questions.csv`, `run_eval.py`, `report.md`, `results/` |

## 데이터 출처와 한계

- 출처: 기업마당 지원사업정보 API(bizinfo.go.kr)
- 범위: 2026-12-02 ~ 12-10에 등록된 공고 중 대표 공고문을 확인할 수 있는 최근 100건. 전체 공고를 대표하지 않습니다.
- 첨부 235개 중 233개를 변환했습니다. 변환하지 못한 첨부는 검색에 들어가지 않습니다.
- 마감 공고는 검색에서 빠집니다. 2026-12-20 기준 검색 대상은 49건입니다.
- 공고 문의처는 기관이 공개한 업무 연락처라 원문 그대로 둡니다(가림 스위치 `MASK_PERSONAL`은 꺼 둠). 서버 로그에는 질문 원문 대신 글자 수만 남깁니다.

## 평가 결과 (2026-12-20)

시연 시나리오 10건을 서비스와, 같은 질문을 자료 없이 받은 GPT 단독에 보내 비교했습니다. LLM은 `gpt-4o-mini`이고 판정은 1차입니다.

| 지표 | 서비스 | GPT 단독 |
|---|---|---|
| 자연어 검색 정답률(정답 공고를 찾아 인용) | 5/7 | 0/7 |
| 근거 일치(인용 문장이 원문과 같음) | 18/18 | 출처 제시 0/10 |
| 근거 없음 처리(답할 수 없는 질문에 근거 없음) | 2/2 | 0/2 |
| 응답 시간 중앙값 | 2.7초 | 약 2.9초 |

건수 질문은 RAG로 세지 않고 "근거 없음"으로 안내합니다. 집계를 SQL로 답하는 기능은 후속 과제입니다. 질문별 결과와 한계는 `evaluation/report.md`에 있습니다.

## 코드 출처

| 구분 | 코드 |
|---|---|
| 수업 코드 기반 | 로컬 LLM(Qwen2.5-1.5B-Instruct) 불러오기와 채팅 모델 사용 방식, LangGraph 툴 호출 흐름, ChatOpenAI 사용 방식. 수업 예제 노트북을 참고해 `rag_service/llm.py`, `rag_service/graph/`에 맞게 다시 작성했습니다 |
| 직접 작성 | `data_pipeline/` 전체, `rag_service/`의 검색·공고별 묶기·프롬프트·출처 복원·API·Qdrant 적재, `ui/`, `evaluation/` |
| 외부 오픈소스 | docling, hwpx-tomd(문서 변환), KURE-v1(`nlpai-lab/KURE-v1`, 임베딩), sentence-transformers, MariaDB, Qdrant, FastAPI, Streamlit, LangChain, LangGraph |

## 비밀값

`.env`는 올리지 않습니다. 저장소에는 값이 빈 `.env.example`만 있습니다. API 키와 DB 비밀번호는 각자 `.env`에 적습니다.

## 작업 규칙

- main에 직접 push하지 않고, `파트/내용` 이름의 브랜치에서 작업한 뒤 PR로 합칩니다. 예: `data/qdrant-load`, `rag/ask-api`, `ui/lineage`, `docs/design`
- PR 본문에 무엇을 바꿨고 어떻게 확인했는지 적습니다. 머지는 "Squash and merge"로 합니다.
- 커밋 메시지는 `종류: 내용`으로 씁니다. 종류는 `feat`, `fix`, `docs`, `chore`입니다.
- `.env`, 덤프(`*.sql.gz`), 수집 원본(`data_pipeline/data/`)은 올리지 않습니다.
