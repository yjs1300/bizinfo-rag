-- ============================================================================
-- 청크(조각) 확인 SQL
-- ============================================================================
-- [사용법] 터미널에서 (비밀번호는 컨테이너 안의 설정을 쓰므로 화면에 나오지 않습니다)
--   docker exec -i project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag --table' < check_chunks.sql
-- 또는 DBeaver 같은 DB 도구에 붙여 넣고 하나씩 실행해도 됩니다.
-- 모두 "읽기만" 하는 SELECT 문이라 DB를 바꾸지 않습니다.
-- ============================================================================

-- 1. 출처별 조각 수: attachment(첨부 본문) / api_summary(API 사업개요, 1,000이어야 함)
SELECT source_type, chunk_type, COUNT(*) AS 조각수, ROUND(AVG(char_len)) AS 평균글자수, MAX(char_len) AS 최대글자수
FROM document_chunks
GROUP BY source_type, chunk_type;

-- 2. 조각이 하나도 없는 공고: 0이어야 합니다(모든 공고가 검색될 수 있어야 하므로).
SELECT COUNT(*) AS 조각없는공고 FROM announcements a
WHERE NOT EXISTS (SELECT 1 FROM document_chunks c WHERE c.announcement_id = a.announcement_id);

-- 3. (참고) 조각에 들어 있는 전화번호·이메일 수. 현재 마스킹을 꺼서(원문 사용) 0이 아닌 게 정상입니다.
--    마스킹 스위치(MASK_PERSONAL)를 켜고 다시 청킹하면 0이 되어야 합니다.
SELECT
  SUM(content REGEXP '(^|[^0-9])0[0-9]{1,3}\\)?[-. ]{0,2}[0-9]{3,4}[-. ][0-9]{4}([^0-9]|$)') AS 남은전화번호,
  SUM(content REGEXP '(^|[^*A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\\.[A-Za-z]') AS 남은이메일
FROM document_chunks;

-- 4. 조각이 많은 문서 상위 5개(아주 긴 공고문이 검색 결과를 독차지하지 않는지 볼 때 사용)
SELECT a.title, COUNT(*) AS 조각수
FROM document_chunks c JOIN announcements a ON a.announcement_id = c.announcement_id
WHERE c.source_type = 'attachment'
GROUP BY c.document_id, a.title
ORDER BY 조각수 DESC LIMIT 5;

-- 5. 공고 하나의 조각을 순서대로 눈으로 보기 (ID를 바꿔 다른 공고도 볼 수 있습니다)
--    embed_text 첫 줄의 '공고: 공고명 | 섹션: 섹션 제목'이 "머리표"입니다.
SELECT seq, source_type, chunk_type, page_no, section_title, char_len, LEFT(embed_text, 150) AS 앞부분
FROM document_chunks
WHERE announcement_id = (SELECT announcement_id FROM document_chunks WHERE source_type = 'attachment' LIMIT 1)
ORDER BY source_type DESC, seq;

-- 6. 사업개요 조각 예시 3개
SELECT announcement_id, LEFT(embed_text, 200) AS 앞부분
FROM document_chunks WHERE source_type = 'api_summary' LIMIT 3;
