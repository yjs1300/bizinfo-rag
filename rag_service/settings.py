"""환경 변수 기반 설정 모듈.

루트 `.env`를 읽어 DB·Qdrant 접속 정보와 LLM 공급자 설정을 `Settings`로 묶는다.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
_PROVIDERS = ("qwen", "openai")


@dataclass(frozen=True)
class Settings:
    """rag_service 실행 설정.

    Attributes:
        db_host: MariaDB 호스트.
        db_port: MariaDB 포트.
        db_user: MariaDB 사용자.
        db_password: MariaDB 비밀번호. 없으면 빈 문자열.
        db_name: MariaDB 데이터베이스 이름.
        qdrant_url: Qdrant 주소.
        llm_provider: LLM 공급자(`qwen` 또는 `openai`).
        qwen_model: Qwen 모델 이름.
        openai_model: OpenAI 모델 이름.
        openai_api_key: OpenAI API 키. `openai` 공급자일 때만 필요하다.
    """

    db_host: str
    db_port: int
    db_user: str
    db_password: str = field(repr=False)
    db_name: str
    qdrant_url: str
    llm_provider: str
    qwen_model: str
    openai_model: str
    openai_api_key: str | None = field(repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """환경 변수에서 설정을 만든다.

        Args:
            env: 사용할 환경 변수 매핑. `None`이면 루트 `.env`를 (이미 있는
                환경 변수를 덮어쓰지 않고) 읽은 뒤 `os.environ`을 쓴다.

        Returns:
            검증을 마친 설정.

        Raises:
            ValueError: 지원하지 않는 `LLM_PROVIDER`이거나, `openai`인데
                `OPENAI_API_KEY`가 없을 때, 또는 `DB_PORT`가 정수가 아닐 때.
        """
        if env is None:
            load_dotenv(_ENV_PATH, override=False)
            env = os.environ

        provider = env.get("LLM_PROVIDER", "qwen")
        if provider not in _PROVIDERS:
            raise ValueError(f"지원하지 않는 LLM_PROVIDER: {provider}")

        api_key = env.get("OPENAI_API_KEY") or None
        if provider == "openai" and api_key is None:
            raise ValueError("LLM_PROVIDER=openai 이면 OPENAI_API_KEY가 필요하다")

        return cls(
            db_host=env.get("DB_HOST", "127.0.0.1"),
            db_port=int(env.get("DB_PORT", "3380")),
            db_user=env.get("DB_USER", "manager"),
            db_password=env.get("DB_PASSWORD", ""),
            db_name=env.get("DB_NAME", "support_rag"),
            qdrant_url=env.get("QDRANT_URL", "http://127.0.0.1:6333"),
            llm_provider=provider,
            qwen_model=env.get("QWEN_MODEL", "Qwen/Qwen2.5-1.5B-Instruct"),
            openai_model=env.get("OPENAI_MODEL", "gpt-4o-mini"),
            openai_api_key=api_key,
        )
