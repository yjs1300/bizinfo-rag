-- normalize_announcements.py 실행 후 DBeaver에서 확인하는 SQL입니다.
-- 기준일은 예시로 '2026-12-14'를 씁니다. 필요하면 바꿔서 실행하세요.
-- 모두 "읽기만" 하는 SELECT 문이라 DB를 바꾸지 않습니다.
-- 터미널에서 한 번에 실행하는 방법(비밀번호는 컨테이너 안 설정을 써서 화면에 나오지 않음):
--   docker exec -i project1-db sh -c 'mariadb -umanager -p"$MARIADB_PASSWORD" support_rag --table' < check_normalize.sql
-- [주의] DBeaver에서 실행할 때 자동 확정(Auto-Commit)이 꺼져 있으면, SELECT만 해도 표를 붙잡아
--        다른 프로그램(정규화·청크 스크립트)이 멈출 수 있습니다. 다 본 뒤에는 Commit 또는 연결 끊기를 해 주세요.

-- 1. 신청기간 종류별 공고 수: unknown이 0이거나 아주 적어야 합니다.
SELECT period_type, COUNT(*) AS cnt FROM announcements GROUP BY period_type ORDER BY cnt DESC;

-- 2. 기준일에 신청 가능한 공고 수: 날짜가 있는 공고는 기간 안, 날짜가 없는 공고는 기한 없음으로 봅니다.
SELECT COUNT(*) AS open_cnt FROM announcements
WHERE (period_type = 'fixed' AND '2026-12-14' BETWEEN COALESCE(apply_start, '1900-01-01') AND apply_end)
   OR period_type IN ('until_budget', 'always', 'first_come', 'until_filled', 'varies', 'tbd');

-- 3. 지역별 공고 수: 전국 공고는 '전국' 한 행으로 따로 셉니다.
SELECT region, COUNT(*) AS cnt FROM announcement_regions GROUP BY region ORDER BY cnt DESC;

-- 4. 지역이 둘 이상인 공고 예시: [대구ㆍ경북] 같은 공고가 지역 두 행으로 나뉘었는지 봅니다.
SELECT a.title, GROUP_CONCAT(r.region ORDER BY r.region) AS regions
FROM announcements a JOIN announcement_regions r ON r.announcement_id = a.announcement_id
GROUP BY a.announcement_id HAVING COUNT(*) > 1 LIMIT 10;

-- 5. 경북 지역에서 기준일에 신청 가능한 소상공인 대상 공고 (실제 검색 필터의 예)
SELECT a.announcement_id, a.title, a.period_type, a.apply_end
FROM announcements a
JOIN announcement_regions r ON r.announcement_id = a.announcement_id
WHERE r.region IN ('경북', '전국')
  AND a.target = '소상공인'
  AND ((a.period_type = 'fixed' AND '2026-12-14' BETWEEN COALESCE(a.apply_start, '1900-01-01') AND a.apply_end)
       OR a.period_type <> 'fixed')
GROUP BY a.announcement_id
ORDER BY a.apply_end IS NULL, a.apply_end
LIMIT 20;

-- 6. 변경·재공고: 종류별 수와, 데이터 안에서 원래 공고를 찾은 경우
SELECT revision_type, COUNT(*) AS cnt FROM announcements WHERE notice_kind = 'revision' GROUP BY revision_type;
SELECT n.title AS revision_title, o.title AS original_title
FROM announcements n JOIN announcements o ON o.announcement_id = n.supersedes_id;

-- 7. 마스킹 확인: 0이어야 합니다.
SELECT COUNT(*) AS unmasked_phone FROM announcements
WHERE contact_masked REGEXP '0[0-9]{1,2}-[0-9]{3,4}-[0-9]{4}'
   OR summary_text REGEXP '0[0-9]{1,2}-[0-9]{3,4}-[0-9]{4}';

-- 8. 원래 값과 정리된 값 나란히 보기 (눈으로 확인)
SELECT application_period_raw, apply_start, apply_end, period_type, contact, contact_masked
FROM announcements ORDER BY RAND() LIMIT 15;
