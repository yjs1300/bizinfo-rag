-- 정규화 단계에서 추가하는 칸과 테이블입니다.
-- 원래 값(application_period_raw, contact, summary_html)은 그대로 두고, 옆에 정리된 값을 추가합니다.
-- IF NOT EXISTS를 써서 여러 번 실행해도 안전합니다. normalize_announcements.py가 자동으로 실행합니다.

ALTER TABLE announcements
    ADD COLUMN IF NOT EXISTS summary_text TEXT NULL COMMENT '사업개요 HTML을 글자로 바꾼 값(검색·임베딩용)',
    ADD COLUMN IF NOT EXISTS apply_start DATE NULL COMMENT '신청 시작일: 날짜가 있는 공고만',
    ADD COLUMN IF NOT EXISTS apply_end DATE NULL COMMENT '신청 마감일: 날짜가 있는 공고만',
    ADD COLUMN IF NOT EXISTS period_type VARCHAR(20) NULL COMMENT 'fixed/until_budget/always/first_come/until_filled/varies/tbd/unknown',
    ADD COLUMN IF NOT EXISTS region_label VARCHAR(100) NULL COMMENT '제목 앞 [지역] 원래 표기',
    ADD COLUMN IF NOT EXISTS notice_kind VARCHAR(20) NOT NULL DEFAULT 'original' COMMENT 'original 일반 / revision 변경·정정·재공고 등',
    ADD COLUMN IF NOT EXISTS revision_type VARCHAR(20) NULL COMMENT '변경/정정/재공고/추가/연장',
    ADD COLUMN IF NOT EXISTS base_title VARCHAR(500) NULL COMMENT '변경 표현을 뺀 제목(원래 공고 찾기용)',
    ADD COLUMN IF NOT EXISTS supersedes_id VARCHAR(100) NULL COMMENT '이 공고가 대체하는 이전 공고 ID(데이터 안에 있을 때만)',
    ADD COLUMN IF NOT EXISTS contact_masked TEXT NULL COMMENT '전화·이메일을 가린 문의처',
    ADD COLUMN IF NOT EXISTS content_hash CHAR(64) NULL COMMENT '정리된 주요 내용의 지문: 증분 갱신 때 변경 확인',
    ADD COLUMN IF NOT EXISTS normalized_at DATETIME NULL COMMENT '정규화 시각(UTC)',
    -- 마감 표시: 마감일(apply_end)이 오늘보다 지난 공고는 0. 지우지 않고 표시만 해서 기록을 남깁니다.
    -- 날짜가 없는 공고(예산 소진시까지 등)는 마감 여부를 알 수 없어 1(진행 중)로 둡니다.
    -- 검색할 때는 WHERE is_active = 1 로 마감 공고를 뺍니다.
    ADD COLUMN IF NOT EXISTS is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '1 진행 중 / 0 마감(마감일 지남)';

CREATE INDEX IF NOT EXISTS idx_announcements_period ON announcements (period_type, apply_end);
CREATE INDEX IF NOT EXISTS idx_announcements_base_title ON announcements (base_title(100));
CREATE INDEX IF NOT EXISTS idx_announcements_active ON announcements (is_active);

-- 공고 1건이 여러 지역에 걸칠 수 있어 별도 표로 나눕니다. 예: [대구ㆍ경북] -> 대구, 경북 두 행
-- 전국 공고는 region='전국' 한 행입니다. 지역 검색은 WHERE region IN ('경북','전국') 형태로 합니다.
CREATE TABLE IF NOT EXISTS announcement_regions (
    announcement_id VARCHAR(100) NOT NULL COMMENT '공고 ID',
    region VARCHAR(20) NOT NULL COMMENT '시도 약칭 17개 또는 전국',
    source VARCHAR(20) NOT NULL COMMENT 'title 제목 / hashtag 해시태그 / organization 소관기관 / default 기본값',
    PRIMARY KEY (announcement_id, region),
    INDEX idx_regions_region (region),
    CONSTRAINT fk_regions_announcement FOREIGN KEY (announcement_id)
        REFERENCES announcements (announcement_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
