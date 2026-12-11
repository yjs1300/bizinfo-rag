"""임베딩 모델(KURE-v1)을 한 곳에서 관리하는 모듈입니다. 팀원에게 이 파일을 그대로 넘깁니다.

[왜 파일을 따로 두나요?]
  조각(문서)과 질문은 반드시 "같은 모델, 같은 설정"으로 벡터를 만들어야 서로 비교할 수 있습니다.
  자로 잰 길이와 줄자로 잰 길이를 비교하려면 단위가 같아야 하는 것과 같습니다.
  그래서 모델 이름·설정을 이 파일 한 곳에만 적고, 데이터 담당(embed_chunks.py)과
  검색 담당 팀원(질문 임베딩) 모두 이 파일의 함수를 씁니다.

[사용 예]
  from embedding import embed_query, to_vector_text
  vec = embed_query('경북 소상공인 대출 지원 있어?')     # 숫자 1,024개
  sql = 'SELECT chunk_id, VEC_DISTANCE_COSINE(embedding, VEC_FromText(%s)) AS dist ' \\
        'FROM chunk_embeddings ORDER BY dist LIMIT 5'
  cursor.execute(sql, (to_vector_text(vec),))           # 거리가 작을수록 뜻이 가까움

[모델 정보] nlpai-lab/KURE-v1 (고려대 NLP&AI 연구실, BAAI/bge-m3를 한국어로 추가 학습)
  - 벡터 크기 1,024 / 최대 입력 8,192토큰 / 라이선스 MIT
  - 모델 설명서에 질문·문서 앞에 붙이는 말(예: 'query: ')이 없으므로 글을 그대로 넣습니다.
  - 처음 실행할 때 인터넷에서 모델 파일(약 2.3GB)을 내려받아 ~/.cache/huggingface에 저장하고,
    그 뒤로는 저장된 파일을 씁니다. 글은 외부로 보내지 않고 이 컴퓨터 안에서만 계산합니다(비용 0원).
"""
import numpy as np

MODEL_NAME = 'nlpai-lab/KURE-v1'
DIMENSION = 1024
MAX_SEQ_LENGTH = 2048   # 한 번에 읽는 최대 토큰 수. 조각은 최대 약 1,400자라 충분하고, 메모리를 아낍니다.

_model = None           # 모델은 무거워서(약 2.3GB) 처음 한 번만 불러오고 계속 재사용합니다.


def device():
    """계산할 장치: Mac의 GPU(MPS)를 쓸 수 있으면 GPU, 아니면 CPU"""
    import torch
    if torch.backends.mps.is_available():
        return 'mps'
    if torch.cuda.is_available():
        return 'cuda'
    return 'cpu'


def get_model():
    """모델을 불러옵니다(처음 한 번만). 두 번째부터는 이미 불러온 것을 돌려줍니다."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME, device=device())
        _model.max_seq_length = MAX_SEQ_LENGTH
        # sentence-transformers 6부터 함수 이름이 바뀌었습니다. 팀원 PC의 버전이 달라도 동작하게 둘 다 지원합니다.
        get_dim = getattr(_model, 'get_embedding_dimension', None) or _model.get_sentence_embedding_dimension
        dim = get_dim()
        if dim != DIMENSION:
            raise ValueError(f'모델 벡터 크기가 {dim}입니다. {DIMENSION}이어야 합니다.')
    return _model


def embed_texts(texts, batch_size=16, show_progress=False):
    """여러 글을 한 번에 벡터로 바꿉니다. 돌려주는 값: (글 개수 x 1024) 숫자 표

    normalize_embeddings=True: 벡터 길이를 1로 맞춥니다(정규화).
      길이를 맞춰 두면 '방향'만 비교하게 되어, 글이 길든 짧든 뜻이 얼마나 가까운지만 봅니다.
      이것이 코사인 거리(cosine distance)로 비교하는 이유입니다.
    """
    vectors = get_model().encode(list(texts), batch_size=batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=show_progress)
    return vectors.astype(np.float32)


def embed_query(text):
    """질문 하나를 벡터(숫자 1,024개 목록)로 바꿉니다. 검색 담당 팀원이 쓰는 함수입니다."""
    return embed_texts([text])[0].tolist()


def to_vector_text(vector):
    """벡터를 MariaDB의 VEC_FromText()가 읽는 글 모양 '[0.12,-0.03,...]'으로 바꿉니다."""
    return '[' + ','.join(f'{float(x):.7g}' for x in vector) + ']'
