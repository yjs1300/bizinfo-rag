# bizinfo-rag

지원사업 공고 RAG 프로젝트 (AI 데이터 실무 기말)

설계 문서: `design/설계개요.md`

## 폴더

| 폴더 | 내용 |
|---|---|
| `data_pipeline/` | 수집 → 이행 → 청킹 → 임베딩 (데이터 파트) |
| `ui/` | Streamlit 화면 (UI 파트) |
| `rag_service/` | RAG API 백엔드. 설계: `rag_service/docs/설계서.md` |
| `design/` | 설계 개요, 요청서 |

## 환경 구성 (처음 한 번, 저장소 루트에서)

1. `cp .env.example .env` 후 `DB_ROOT_PASSWORD`, `DB_PASSWORD`에 값 적기
2. `ln -s ../.env data_pipeline/.env`
   데이터 스크립트는 자기 폴더의 `.env`만 읽기 때문입니다.
3. `docker compose up -d`
   MariaDB 11.8, 컨테이너 `project1-db`, 포트 `127.0.0.1:3380`
4. 덤프 복원: 데이터 담당에게 받은 덤프를 `data_pipeline/share/`에 두고

   ```bash
   gunzip -c data_pipeline/share/support_rag_share_20261211.sql.gz | docker exec -i project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag'
   ```

5. 확인: 아래 명령의 결과가 `10820`이면 정상

   ```bash
   docker exec project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag -e "SELECT COUNT(*) FROM chunk_embeddings"'
   ```

6. Python 환경: 아래 "Python 환경 (uv)"를 따릅니다.

※ 각 파트 README의 `docker compose up -d`는 저장소 루트에서 실행합니다.

## Python 환경 (uv)

저장소 전체의 Python 환경을 [uv](https://docs.astral.sh/uv/)로 한 번에 관리합니다. 패키지 목록은 루트 `pyproject.toml`, 정확한 버전은 `uv.lock`에 있습니다. 가상환경은 루트 `.venv` 하나입니다.

1. uv 설치 (처음 한 번)
   - Mac: `brew install uv`
   - Windows: `winget install --id=astral-sh.uv -e`
2. 저장소 루트에서 `uv sync --all-groups`
   Python 3.11이 없으면 uv가 알아서 받습니다. 파트 하나만 필요하면 `uv sync --group ui`처럼 씁니다.
3. 실행은 `uv run`을 붙입니다. 가상환경을 켜지 않아도 됩니다.

   ```bash
   uv run python data_pipeline/search_test.py "마을기업 지정 요건"
   ```

   ```bash
   cd ui && uv run streamlit run app.py
   ```

   화면은 `ui` 폴더에서 실행해야 `ui/.streamlit/config.toml`의 색상 설정이 적용됩니다.

- 패키지를 추가할 때는 `uv add --group rag 패키지이름`처럼 그룹을 지정하고, 바뀐 `pyproject.toml`과 `uv.lock`을 함께 커밋합니다.
- 파트 폴더의 `requirements.txt`는 팀원 원본으로 그대로 둡니다. 버전을 바꿀 때는 `pyproject.toml`도 함께 맞춥니다.

## 작업 규칙

GitHub 무료 플랜이라 main 보호 기능을 쓸 수 없어서, 아래 규칙을 약속으로 지킵니다.

1. main에 직접 push하지 않는다.
2. 작업은 브랜치를 만들어서 한다.
   - 이름: `파트/내용` 예) `data/qdrant-load`, `rag/ask-api`, `ui/lineage`, `docs/design`
3. 작업이 끝나면 PR(Pull Request)을 연다.
   - 본문에 무엇을 바꿨는지, 어떻게 확인했는지 적는다.
4. 다른 팀원 1명이 확인하고 승인한 뒤 머지한다. 자기 PR은 자기가 머지하지 않는다.
5. 머지는 "Squash and merge"로 한다.
6. 커밋 메시지는 `종류: 내용`으로 쓴다.
   - 종류: `feat` 기능, `fix` 수정, `docs` 문서, `chore` 설정·환경
7. `.env`, 덤프(`*.sql.gz`), 수집 원본(`data_pipeline/data/`)은 올리지 않는다.
