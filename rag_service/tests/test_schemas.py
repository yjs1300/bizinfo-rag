"""요청·응답 모델 테스트."""

import pytest
from pydantic import ValidationError

from rag_service.schemas import AskRequest, AskResponse

_EXAMPLE_RESPONSE = {
    "answer_type": "rag",
    "answer": "관련 공고는 2건입니다.",
    "answer_lines": ["○○ 지원사업: 대상은 업력 7년 이내 소상공인입니다. [1]"],
    "citations": [
        {
            "n": 1,
            "announcement_id": "PBLN_0001",
            "chunk_id": "c1",
            "title": "○○ 지원사업",
            "agency": "○○부",
            "field": "지원대상",
            "snippet": "근거 문장 일부",
            "page_no": 3,
        }
    ],
    "notices": [
        {
            "announcement_id": "PBLN_0001",
            "title": "○○ 지원사업",
            "agency": "○○부",
            "category": "금융",
            "status": "open",
            "d_day": "D-12",
            "apply_start": "2026-12-01",
            "apply_end": "2026-12-31",
            "cited_n": 1,
        }
    ],
    "latency_ms": 2400,
    "error_message": None,
}


def test_question_blank_rejected() -> None:
    """공백만 있는 질문은 거부한다."""
    with pytest.raises(ValidationError):
        AskRequest(question="   ", session_id="s1")


def test_question_too_long_rejected() -> None:
    """501자 질문은 거부한다."""
    with pytest.raises(ValidationError):
        AskRequest(question="가" * 501, session_id="s1")


@pytest.mark.parametrize("session_id", ["", "s" * 101])
def test_session_id_length_rejected(session_id: str) -> None:
    """session_id가 비었거나 100자를 넘으면 거절한다."""
    with pytest.raises(ValidationError):
        AskRequest(question="q", session_id=session_id)


def test_session_id_boundary_ok() -> None:
    """session_id 1자와 100자는 받아들인다."""
    assert AskRequest(question="q", session_id="s").session_id == "s"
    assert len(AskRequest(question="q", session_id="s" * 100).session_id) == 100


def test_question_stripped() -> None:
    """질문 앞뒤 공백은 제거한다."""
    assert AskRequest(question="  업력 ", session_id="s1").question == "업력"


def test_ask_response_example() -> None:
    """설계 개요 3.4.3 예시가 통과하고 score 필드는 없다."""
    response = AskResponse.model_validate(_EXAMPLE_RESPONSE)

    assert response.answer_type == "rag"
    assert response.citations[0].page_no == 3
    assert "score" not in AskResponse.model_fields
    assert "score" not in response.model_dump_json()
    assert "score" not in type(response.citations[0]).model_fields


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
