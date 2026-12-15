"""Settings.from_env 테스트."""

import pytest

from rag_service.settings import Settings


def test_defaults() -> None:
    """환경 변수가 거의 없을 때 설계서 9.1의 기본값을 쓴다."""
    settings = Settings.from_env({"DB_PASSWORD": "x"})

    assert settings.db_host == "127.0.0.1"
    assert settings.db_port == 3380
    assert settings.db_user == "manager"
    assert settings.db_name == "support_rag"
    assert settings.db_password == "x"
    assert settings.qdrant_url == "http://127.0.0.1:6333"
    assert settings.llm_provider == "qwen"
    assert settings.qwen_model == "Qwen/Qwen2.5-1.5B-Instruct"
    assert settings.openai_model == "gpt-4o-mini"
    assert settings.openai_api_key is None


def test_unknown_provider() -> None:
    """지원하지 않는 LLM_PROVIDER는 ValueError."""
    with pytest.raises(ValueError):
        Settings.from_env({"LLM_PROVIDER": "claude"})


def test_openai_requires_key() -> None:
    """openai 공급자는 API 키가 없으면 ValueError."""
    with pytest.raises(ValueError):
        Settings.from_env({"LLM_PROVIDER": "openai"})


def test_repr_hides_secrets() -> None:
    """repr에 DB 비밀번호와 API 키가 나오지 않는다."""
    settings = Settings.from_env(
        {"DB_PASSWORD": "pw-secret-1", "LLM_PROVIDER": "openai", "OPENAI_API_KEY": "key-secret-2"}
    )

    text = repr(settings)

    assert "pw-secret-1" not in text
    assert "key-secret-2" not in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
