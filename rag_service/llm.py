"""설정에 따라 채팅 모델을 만드는 모듈."""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from rag_service.settings import Settings

_MAX_NEW_TOKENS = 512


def create_chat_model(settings: Settings) -> BaseChatModel:
    """`LLM_PROVIDER`에 맞는 채팅 모델을 만든다.

    Args:
        settings: 실행 설정.

    Returns:
        `qwen`이면 로컬 Qwen 채팅 모델, `openai`이면 `ChatOpenAI`.
    """
    if settings.llm_provider == "openai":
        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0,
        )
    return _create_qwen_model(settings)


def _create_qwen_model(settings: Settings) -> BaseChatModel:
    """로컬 Qwen 모델을 불러 채팅 모델로 감싼다.

    무거운 라이브러리는 이 분기에서만 가져온다.
    """
    import torch
    from langchain_huggingface import ChatHuggingFace, HuggingFacePipeline
    from transformers import pipeline

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    text_pipeline = pipeline(
        "text-generation",
        model=settings.qwen_model,
        device=device,
        max_new_tokens=_MAX_NEW_TOKENS,
        do_sample=False,
        return_full_text=False,
    )
    return ChatHuggingFace(llm=HuggingFacePipeline(pipeline=text_pipeline))
