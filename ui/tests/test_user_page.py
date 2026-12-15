"""화면이 실제 서버 응답 형식을 오류 없이 그리는지 확인하는 테스트.

실행 (저장소 루트): uv run python -m pytest ui/tests
"""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

UI_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UI_DIR))

import api_client  # noqa: E402
import mock_data  # noqa: E402
import ui_parts as ui  # noqa: E402


def make_citation(n: int, announcement_id: str) -> dict:
    """비어 있을 수 있는 값을 모두 None으로 둔 출처를 만든다."""
    return {"n": n, "announcement_id": announcement_id, "chunk_id": f"chunk-{announcement_id}",
            "title": f"공고 {announcement_id}", "agency": None, "field": None,
            "snippet": "## 제목\n- 첫 줄", "page_no": None}


def make_answer(announcement_id: str) -> dict:
    """서버의 AskResponse와 같은 모양의 답변을 만든다."""
    return {"answer_type": "rag", "answer": "요약", "answer_lines": ["내용 <b>굵게</b> [1]"],
            "citations": [make_citation(1, announcement_id)],
            "notices": [
                {"announcement_id": announcement_id, "title": "인용 공고", "agency": None, "category": None,
                 "status": "open", "d_day": None, "apply_end": None, "cited_n": 1},
                {"announcement_id": f"{announcement_id}-other", "title": "인용 안 된 공고", "agency": None,
                 "category": None, "status": "open", "d_day": None, "apply_end": None, "cited_n": None}],
            "latency_ms": 10, "error_message": None}


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    """서버 호출을 실제 응답 형식으로 바꾼 화면을 돌려준다."""
    answers = iter([make_answer("A"), make_answer("B")])

    def fake_notice(announcement_id: str, chunk_ids: list[str] | None = None) -> dict:
        """chunk_ids가 없으면 서버처럼 본문을 비워 돌려준다."""
        body = [{"chunk_id": c, "seq": 1, "section_title": None, "text": "## 제목\n| 가 | 나 |\n|---|---|\n| 1 | 2 |",
                 "is_evidence": True} for c in chunk_ids or []]
        return {"announcement_id": announcement_id, "title": "공고", "agency": None, "apply_start": None,
                "apply_end": None, "status": "open", "target_text": None, "regions": [], "category": None,
                "source_url": None, "body": body}

    def fake_lineage(chunk_id: str) -> dict:
        """Qdrant 전환 전이고 첨부 문서가 없는 청크의 계보를 돌려준다."""
        return {"announcement": {"announcement_id": "A", "title": "공고"}, "qdrant": None,
                "rdb": {"document_chunks": {"chunk_id": chunk_id}, "documents": None, "announcements": {}}}

    monkeypatch.setattr(api_client, "USE_MOCK", False)
    monkeypatch.setattr(api_client, "ask", lambda *args: next(answers))
    monkeypatch.setattr(api_client, "get_notice", fake_notice)
    monkeypatch.setattr(api_client, "get_lineage", fake_lineage)
    return AppTest.from_file(str(UI_DIR / "app.py"), default_timeout=30).run()


def click(app: AppTest, label: str, index: int = 0) -> None:
    """이름이 같은 버튼 중 index번째를 누른다."""
    [button for button in app.button if button.label == label][index].click().run()


def shown_text(app: AppTest) -> str:
    """화면에 나온 글을 한데 모은다."""
    return "\n".join(item.value for item in [*app.markdown, *app.caption])


def test_detail_renders_when_qdrant_and_values_are_null(app: AppTest) -> None:
    """qdrant·documents가 null이고 값이 비어 있어도 상세와 계보가 열린다."""
    app.button(key="ex_0").click().run()
    click(app, "원문 보기")

    text = shown_text(app)
    assert not app.exception
    assert [item.label for item in app.expander] == ["데이터 계보 펼치기"]
    assert "None" not in text
    assert "유사도" not in text
    assert "Qdrant" not in text
    assert "가상 데이터" not in text


def test_old_answer_shows_its_own_evidence(app: AppTest) -> None:
    """두 번째 질문 뒤에 첫 답변의 원문 보기를 눌러도 그 답변의 근거가 나온다."""
    app.button(key="ex_0").click().run()
    app.chat_input[0].set_value("이어서 질문").run()
    click(app, "원문 보기", 0)

    assert not app.exception
    assert app.session_state.detail_id == "A"
    assert "답변 근거 [1]" in shown_text(app)


def test_uncited_notice_explains_empty_body(app: AppTest) -> None:
    """인용되지 않은 공고는 본문이 없다는 안내를 보여 주고 계보는 숨긴다."""
    app.button(key="ex_0").click().run()
    click(app, "상세 보기", 1)

    assert not app.exception
    assert "근거로 쓰이지 않아" in shown_text(app)
    assert not app.expander


def test_upcoming_notice_shows_label_and_period(
    app: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """접수 전 공고는 접수예정 배지와 신청 기간을 보여 준다."""
    answer = make_answer("A")
    answer["notices"][0].update(
        status="upcoming", d_day=None, apply_start="2026-12-17", apply_end="2026-12-23")
    monkeypatch.setattr(api_client, "ask", lambda *args: answer)
    app.button(key="ex_0").click().run()

    text = shown_text(app)
    assert not app.exception
    assert "접수예정" in text
    assert "신청 2026-12-17 ~ 2026-12-23" in text


def test_mock_status_upcoming_before_start() -> None:
    """가짜 데이터도 시작 전이면 upcoming, 시작 당일부터는 마감일로 정한다."""
    tomorrow = {"apply_start": mock_data._d(1), "apply_end": mock_data._d(3)}
    started = {"apply_start": mock_data._d(0), "apply_end": mock_data._d(3)}
    assert (mock_data.status_of(tomorrow), mock_data.d_day(tomorrow)) == ("upcoming", None)
    assert (mock_data.status_of(started), mock_data.d_day(started)) == ("soon", "D-3")


def test_text_helpers_block_html_and_keep_source_shape() -> None:
    """데이터의 HTML은 막고, 출처 번호·기간·표는 원래 뜻대로 보이게 한다."""
    line = ui.answer_line("<script>x</script> 3월~4월 [1]", [{"n": 1}])
    assert "<script>" not in line
    assert "<span class='cite'>1</span>" in line
    assert r"3월\~4월" in line
    assert ui.esc(None) == "정보 없음"
    assert ui.snippet("## 제목\n- 첫 줄") == "제목 - 첫 줄"
    assert ui.snippet("## 요건\n| 1 | 법인 |\n|---|---|\n| 2 | 출자 |") == "요건 1 법인 2 출자"
    assert ui.body_markdown("## 제목\n| 가 |") == "\n**제목**\n\n| 가 |"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
