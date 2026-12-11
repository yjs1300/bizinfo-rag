-- 공고 1건 = announcements의 1행입니다.
-- API가 제공한 공고 ID를 기본키로 사용하여 중복 공고 저장을 막습니다.
CREATE TABLE IF NOT EXISTS announcements (
    announcement_id VARCHAR(100) PRIMARY KEY COMMENT '기업마당 공고 ID',
    title TEXT NOT NULL COMMENT '공고 제목',
    organization TEXT COMMENT '소관기관',
    executing_agency TEXT COMMENT '수행기관',
    category VARCHAR(100) COMMENT '지원분야 대분류',
    subcategory TEXT COMMENT '지원분야 중분류',
    target TEXT COMMENT '지원대상 원문',
    application_period_raw TEXT COMMENT '신청기간 원문: 예산소진 등 비날짜 표현도 보존',
    summary_html LONGTEXT COMMENT 'API 사업개요 HTML 원문, 아직 Markdown 변환 전',
    application_method TEXT COMMENT '신청방법',
    contact TEXT COMMENT '문의처',
    source_url TEXT COMMENT '원문 공고 URL',
    hashtags TEXT COMMENT '해시태그',
    source_created_at VARCHAR(100) COMMENT 'API 등록시각 원문',
    source_updated_at VARCHAR(100) COMMENT 'API 수정시각 원문',
    collected_at VARCHAR(50) NOT NULL COMMENT '시간대가 포함된 수집시각',
    source_run VARCHAR(100) NOT NULL COMMENT '원본 응답이 있는 runs 하위 폴더명',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_announcements_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 문서 1개 = documents의 1행입니다. 한 공고에 여러 문서가 연결됩니다.
CREATE TABLE IF NOT EXISTS documents (
    document_id CHAR(64) PRIMARY KEY COMMENT '다운로드 대상 식별정보로 만든 SHA-256 ID',
    announcement_id VARCHAR(100) NOT NULL COMMENT '문서가 속한 공고 ID',
    role VARCHAR(30) NOT NULL COMMENT 'primary 대표 공고문 / attachment 추가 첨부',
    filename TEXT NOT NULL COMMENT '원본 파일명',
    format VARCHAR(20) COMMENT 'pdf, hwpx, hwp 등',
    download_url TEXT COMMENT '다운로드 주소: 재수집 때 갱신 가능',
    status VARCHAR(40) NOT NULL COMMENT '다운로드 대기/미지원/후순위/변환완료 등 처리상태',
    source_run VARCHAR(100) NOT NULL COMMENT '이번 문서 목록의 수집 폴더명',
    -- 다음 단계에서 실제 파일을 내려받고 파싱하면 채웁니다. 지금은 NULL입니다.
    local_path TEXT COMMENT '다운로드한 원본 파일의 경로',
    content_md LONGTEXT COMMENT '첨부파일에서 추출한 Markdown 본문',
    file_sha256 CHAR(64) COMMENT '다운로드한 파일 내용의 해시: 문서 ID와 다름',
    error_message TEXT COMMENT '다운로드 또는 파싱 실패 이유',
    parsed_at DATETIME COMMENT 'Markdown 변환 완료시각 (추후 UTC 기준 사용)',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_documents_announcement (announcement_id),
    INDEX idx_documents_status (status),
    -- 존재하지 않는 공고에 파일을 연결하지 못하도록 하는 외래키입니다.
    CONSTRAINT fk_documents_announcement FOREIGN KEY (announcement_id)
        REFERENCES announcements (announcement_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
