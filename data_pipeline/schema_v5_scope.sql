-- 공유 범위 표시 칸: 팀원에게 넘길 "확실하게 만든 공고 100건"을 표시합니다.
-- 공고 1,000건은 지우지 않고 그대로 두고(필요하면 나중에 범위를 넓힐 수 있게), 이 칸으로만 구분합니다.
--   in_scope = 1 : 첨부파일까지 모두 변환해 조각·임베딩을 만든 공고(공유 덤프에 들어감)
--   in_scope = 0 : DB에는 있지만 이번 공유 범위 밖(사업개요 조각만 있음)
-- IF NOT EXISTS를 써서 여러 번 실행해도 안전합니다. set_scope.py가 자동으로 실행합니다.

ALTER TABLE announcements
    ADD COLUMN IF NOT EXISTS in_scope TINYINT(1) NOT NULL DEFAULT 0 COMMENT '1 공유 범위(첨부 전체 변환) / 0 범위 밖';

CREATE INDEX IF NOT EXISTS idx_announcements_scope ON announcements (in_scope);
