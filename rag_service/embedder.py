"""질문 임베딩 모듈."""

from embedding import embed_query


class QueryEmbedder:
    """질문을 벡터로 바꾸는 객체.

    청크와 같은 모델·설정을 쓰도록 `data_pipeline/embedding.py`의
    `embed_query`를 그대로 감싼다.
    """

    def embed(self, text: str) -> list[float]:
        """질문 한 건을 벡터로 바꾼다.

        Args:
            text: 질문 글.

        Returns:
            질문 임베딩.
        """
        return embed_query(text)
