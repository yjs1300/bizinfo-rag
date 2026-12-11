-- DBeaver에서 support_rag DB에 연결한 뒤 실행할 수 있습니다.
-- 1. 전체 공고 수와 문서 수를 확인합니다.
SELECT COUNT(*) AS announcement_count FROM announcements;
SELECT COUNT(*) AS document_count FROM documents;

-- 2. 공고 정보와 첨부파일을 공고 ID로 연결해서 봅니다.
-- 한 공고에 문서가 여러 개면 조회 결과에 공고 제목이 반복됩니다.
-- 실제 저장은 분리되어 있고, 조회할 때만 함께 보여주는 것입니다.
SELECT a.announcement_id, a.title, a.organization,
       a.application_period_raw, d.filename, d.role, d.format, d.status
FROM announcements AS a
LEFT JOIN documents AS d ON d.announcement_id = a.announcement_id
ORDER BY a.announcement_id DESC, d.role, d.document_id
LIMIT 30;

-- 3. 다음 단계의 다운로드 대상을 확인합니다.
SELECT format, COUNT(*) AS document_count
FROM documents
WHERE role = 'primary' AND status = 'pending_download'
GROUP BY format;

-- 4. 첨부파일 본문이 채워졌는지 확인합니다. 현재 단계에서는 0건입니다.
SELECT COUNT(*) AS parsed_document_count
FROM documents
WHERE content_md IS NOT NULL;
