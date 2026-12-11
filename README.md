# bizinfo-rag

지원사업 공고 RAG 프로젝트 (AI 데이터 실무 기말)

설계 문서: `design/설계개요.md`

## 폴더

| 폴더 | 내용 |
|---|---|
| `data_pipeline/` | 수집 → 이행 → 청킹 → 임베딩 (데이터 파트) |
| `ui/` | Streamlit 화면 (UI 파트) |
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

6. Python 환경은 파트별 README를 따릅니다: `data_pipeline/README.md`, `ui/README.md`

※ 각 파트 README의 `docker compose up -d`는 저장소 루트에서 실행합니다.
