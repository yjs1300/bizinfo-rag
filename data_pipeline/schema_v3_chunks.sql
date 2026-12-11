-- ============================================================================
-- 청크(조각) 테이블: document_chunks
-- ============================================================================
-- [이 파일이 하는 일]
--   공고문을 "검색하기 좋은 크기의 조각"으로 잘라 담을 표를 만듭니다.
--   chunk_documents.py를 실행하면 이 파일이 자동으로 먼저 실행됩니다.
--
-- [왜 조각으로 자르나요?]
--   공고문 하나는 평균 7,600자, 길면 22만 자입니다. 통째로 검색하면
--   "신청 자격이 뭐야?" 같은 질문에 맞는 부분을 콕 집어낼 수 없습니다.
--   책에 목차와 쪽 번호가 있어야 원하는 부분을 찾기 쉬운 것과 같은 이치입니다.
--
-- [조각의 출처 두 가지]
--   attachment  : 첨부 공고문(PDF·HWPX)을 Markdown으로 바꾼 98개 문서를 잘라 만든 조각
--   api_summary : 기업마당 API의 사업개요(summary_text). 공고 1,000건 모두 1개씩.
--                 첨부가 없는 공고도 검색에 걸리게 하기 위해서입니다.
--
-- [안전장치]
--   CREATE TABLE IF NOT EXISTS: 표가 이미 있으면 건너뜁니다. 여러 번 실행해도 안전합니다.
--   원본(documents.content_md)은 건드리지 않습니다.
-- ============================================================================

CREATE TABLE IF NOT EXISTS document_chunks (
    -- 조각마다 붙는 고유 번호(주민번호 같은 것). "문서ID + 출처 + 순번"으로 만든 64자리 지문이라
    -- 같은 문서를 다시 잘라도 같은 번호가 나옵니다. 다음 단계의 임베딩 표가 이 번호로 연결됩니다.
    chunk_id CHAR(64) PRIMARY KEY COMMENT '문서ID+출처+순번의 SHA-256: 다시 실행해도 같은 값',

    -- 이 조각이 어느 공고에서 나왔는지. 공고 표(announcements)와 연결됩니다.
    announcement_id VARCHAR(100) NOT NULL COMMENT '공고 ID',

    -- 어느 첨부파일에서 나왔는지. 사업개요 조각(api_summary)은 파일이 없어 비어 있습니다(NULL).
    document_id CHAR(64) NULL COMMENT '첨부 문서 ID: api_summary 조각은 NULL',

    source_type VARCHAR(20) NOT NULL COMMENT 'attachment 첨부 본문 / api_summary API 사업개요',

    -- 문서 안에서 몇 번째 조각인지(0부터). 화면에서 앞뒤 조각을 이어 보여줄 때 씁니다.
    seq INT NOT NULL COMMENT '문서 안 순서(0부터)',

    -- 조각이 속한 섹션 제목. 예: "2. 지원 자격". 제목이 없는 앞부분은 NULL.
    section_title VARCHAR(300) NULL COMMENT '섹션 제목(여러 개면 / 로 연결)',

    -- 글 위주인지 표 위주인지. 표는 화면에서 표 모양으로 보여주면 읽기 좋습니다.
    chunk_type VARCHAR(10) NOT NULL COMMENT 'text 글 / table 표',

    -- 화면에 "근거"로 보여줄 본문(Markdown). 마스킹 스위치가 꺼져 있어 원문 그대로입니다.
    content TEXT NOT NULL COMMENT '본문(Markdown)',

    -- 임베딩 모델에 넣을 글 = 머리표 + 본문.
    -- 머리표 예: 공고: 2026년 라이브커머스 지원사업 공고 | 섹션: 2. 지원 자격
    -- 조각만 따로 떼어 봐도 어느 공고의 어느 부분인지 알 수 있게 합니다.
    embed_text TEXT NOT NULL COMMENT '머리표(공고명·섹션) + 본문: 임베딩 입력',

    -- PDF에서 몇 쪽인지. 쪽 구분 표시(page-break)가 있는 문서만 채웁니다.
    page_no INT NULL COMMENT 'PDF 쪽 번호(알 수 있을 때만)',

    char_len INT NOT NULL COMMENT '본문 글자 수',

    -- embed_text의 지문. 글자가 한 자라도 바뀌면 값이 달라집니다.
    -- 다음 단계에서 "지문이 바뀐 조각만 다시 임베딩"하는 데 씁니다(증분 갱신).
    content_hash CHAR(64) NOT NULL COMMENT 'embed_text의 SHA-256: 바뀐 조각만 다시 임베딩',

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '처음 만든 시각',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '내용이 바뀐 시각',

    -- 같은 문서·같은 순번의 조각이 두 개 생기지 않게 막습니다.
    UNIQUE KEY uq_chunks_position (announcement_id, source_type, document_id, seq),
    -- 공고별·출처별로 빨리 찾기 위한 색인(책의 찾아보기 같은 것)
    INDEX idx_chunks_announcement (announcement_id),
    INDEX idx_chunks_document (document_id),
    INDEX idx_chunks_source (source_type),

    -- 외래키: 없는 공고·없는 문서에 조각이 붙지 않도록 막는 규칙입니다.
    -- 공고가 지워지면 그 공고의 조각도 함께 지워집니다(ON DELETE CASCADE).
    CONSTRAINT fk_chunks_announcement FOREIGN KEY (announcement_id)
        REFERENCES announcements (announcement_id) ON DELETE CASCADE,
    CONSTRAINT fk_chunks_document FOREIGN KEY (document_id)
        REFERENCES documents (document_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
