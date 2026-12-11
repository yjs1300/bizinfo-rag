-- ============================================================================
-- 임베딩 테이블: chunk_embeddings
-- ============================================================================
-- [이 파일이 하는 일]
--   조각(document_chunks)마다 "뜻을 숫자 1,024개로 나타낸 목록(벡터)"을 저장할 표를 만듭니다.
--   embed_chunks.py를 실행하면 이 파일이 자동으로 먼저 실행됩니다.
--
-- [임베딩·벡터가 뭔가요? - 비유]
--   지도에서 장소를 (위도, 경도) 두 숫자로 나타내면, 가까운 장소를 숫자로 계산해 찾을 수 있습니다.
--   임베딩은 글의 "뜻"을 숫자 1,024개 좌표로 나타낸 것입니다.
--   "소상공인 대출"과 "자영업자 융자"는 글자는 달라도 뜻이 비슷해 좌표가 가깝습니다.
--   질문도 같은 방법으로 좌표로 바꾼 뒤, 가장 가까운 조각을 찾는 것이 "의미 검색"입니다.
--
-- [왜 조각 표와 따로 두나요?]
--   벡터는 크고(1,024개 숫자) 모델이 바뀌면 통째로 다시 만들어야 합니다.
--   조각 표(글)와 임베딩 표(숫자)를 나누면, 모델을 바꿀 때 이 표만 다시 채우면 됩니다.
--
-- [벡터 색인(인덱스)을 만들지 않는 이유]
--   조각이 3,485개뿐이라 전체를 다 비교해도 0.1초 안팎입니다. 수십만 개가 되면 그때 추가합니다.
-- ============================================================================

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    -- 어느 조각의 벡터인지. 조각 표의 chunk_id와 1:1로 연결됩니다.
    chunk_id CHAR(64) PRIMARY KEY COMMENT 'document_chunks.chunk_id',

    -- 숫자 1,024개 목록. MariaDB 11.7부터 쓸 수 있는 벡터 전용 칸입니다.
    -- 길이가 1로 맞춰진(정규화된) 벡터를 저장하므로 코사인 거리로 비교합니다.
    embedding VECTOR(1024) NOT NULL COMMENT 'KURE-v1 벡터(정규화됨), 거리: 코사인',

    -- 어떤 모델로 만든 벡터인지. 질문도 반드시 같은 모델로 바꿔야 비교할 수 있습니다.
    model VARCHAR(100) NOT NULL COMMENT '임베딩 모델 이름',

    -- 임베딩할 때의 조각 지문(content_hash). 조각 글이 바뀌면 지문이 달라지므로
    -- "embedded_hash와 content_hash가 다른 조각만 다시 임베딩"할 수 있습니다(증분 갱신).
    embedded_hash CHAR(64) NOT NULL COMMENT '임베딩 당시 document_chunks.content_hash',

    embedded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '임베딩 시각',

    -- 조각이 지워지면 그 조각의 벡터도 함께 지워집니다.
    CONSTRAINT fk_embeddings_chunk FOREIGN KEY (chunk_id)
        REFERENCES document_chunks (chunk_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
