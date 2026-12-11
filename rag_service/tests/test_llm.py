"""create_chat_model 테스트."""

import pytest
from langchain_openai import ChatOpenAI

from rag_service.llm import create_chat_model
from rag_service.settings import Settings


def test_openai_model() -> None:
    """openai 공급자는 네트워크 호출 없이 ChatOpenAI를 만든다."""
    settings = Settings.from_env(
        {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "fake-key"}
    )
    model = create_chat_model(settings)
    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "gpt-4o-mini"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
