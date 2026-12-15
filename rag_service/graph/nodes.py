"""그래프 노드와 응답 정리 함수."""

import re
from datetime import date
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from rag_service.clock import today
from rag_service.graph.state import AskState
from rag_service.grouping import GroupingResult, NoticeGroup
from rag_service.prompts import PromptBuilder
from rag_service.retrieval import NoticeRetriever
from rag_service.schemas import AskResponse, Citation, NoticeCard

NO_EVIDENCE = "NO_EVIDENCE"
MAX_TOOL_CALLS = 2
NO_ANSWER_TEXT = "보유한 공고에서 근거를 찾지 못했습니다. 공고에 없는 내용은 답변하지 않습니다."
SOON_DAYS = 7
_SNIPPET_LENGTH = 120
_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_LINE_PREFIX = "- "


def split_answer(text: str) -> tuple[str, list[str]]:
    """답변 글을 요약 한 줄과 목록 줄로 나눈다.

    Args:
        text: LLM 답변 글.

    Returns:
        (answer, answer_lines). answer는 `"- "`로 시작하지 않는 줄을 순서대로
        줄바꿈으로 이은 값이고, answer_lines는 `"- "` 줄(접두어 제거)이다.
        `"- "` 줄이 없으면 글 전체가 answer이고 answer_lines는 빈 목록이다.
    """
    stripped = text.strip()
    plain: list[str] = []
    bullets: list[str] = []
    for line in stripped.splitlines():
        line = line.strip()
        if line.startswith(_LINE_PREFIX):
            bullets.append(line[len(_LINE_PREFIX):])
        elif line:
            plain.append(line)
    if not bullets:
        return stripped, []
    return "\n".join(plain), bullets


def notice_status(
    apply_start: date | None, apply_end: date | None, today: date
) -> tuple[str, str | None]:
    """신청 시작일과 마감일로 공고 상태와 D-day 글을 정한다.

    Args:
        apply_start: 신청 시작일. 없으면 `None`.
        apply_end: 신청 마감일. 없으면 `None`.
        today: 오늘 날짜.

    Returns:
        (status, d_day). 시작일이 오늘보다 뒤면 마감일과 상관없이
        `("upcoming", None)`. 그 밖에는 남은 날이 7 이하면 `soon`, 아니면 `open`이고
        마감일이 없으면 `("open", None)`.
    """
    if apply_start is not None and apply_start > today:
        return "upcoming", None
    if apply_end is None:
        return "open", None
    remaining = (apply_end - today).days
    status = "soon" if remaining <= SOON_DAYS else "open"
    return status, f"D-{remaining}"


def assemble_response(
    answer_text: str,
    evidence: list[NoticeGroup],
    related: list[NoticeGroup],
    searched: bool,
    today: date,
    latency_ms: int,
) -> AskResponse:
    """LLM 답변과 검색 결과로 API 응답을 만든다.

    Args:
        answer_text: LLM 답변 글.
        evidence: 번호가 있는 근거 공고.
        related: 관련 공고 전체.
        searched: 검색 툴을 한 번이라도 실행했는지 여부.
        today: 오늘 날짜(접수 상태 계산용).
        latency_ms: 응답 시간(ms).

    Returns:
        `no_answer`(검색 안 함, 근거 0건, 또는 `NO_EVIDENCE`로 시작하는 답) 또는
        `rag` 응답. 출처는 인용된 공고당 1건(가장 가까운 청크)이다.
    """
    if (
        not searched
        or not evidence
        or answer_text.strip().startswith(NO_EVIDENCE)
    ):
        return AskResponse(
            answer_type="no_answer",
            answer=NO_ANSWER_TEXT,
            answer_lines=[],
            citations=[],
            notices=[],
            latency_ms=latency_ms,
            error_message=None,
        )

    evidence_numbers = {group.n for group in evidence}
    cited = {
        int(number)
        for number in _CITATION_PATTERN.findall(answer_text)
        if int(number) in evidence_numbers
    }
    # 번호가 하나도 남지 않으면 근거 공고 전체를 출처로 본다.
    cited = cited or evidence_numbers

    answer, answer_lines = split_answer(answer_text)
    return AskResponse(
        answer_type="rag",
        answer=answer,
        answer_lines=answer_lines,
        citations=_build_citations([g for g in evidence if g.n in cited]),
        notices=[_build_card(group, cited, today) for group in related],
        latency_ms=latency_ms,
        error_message=None,
    )


def _build_citations(groups: list[NoticeGroup]) -> list[Citation]:
    """출처 공고마다 가장 가까운 청크(`hits[0]`)로 Citation 하나를 만든다."""
    return [
        Citation(
            n=group.n,
            announcement_id=group.announcement_id,
            chunk_id=group.hits[0].chunk_id,
            title=group.title,
            agency=group.organization,
            field=group.hits[0].section_title,
            snippet=group.hits[0].content[:_SNIPPET_LENGTH],
            page_no=group.hits[0].page_no,
        )
        for group in groups
    ]


def _build_card(group: NoticeGroup, cited: set[int], today: date) -> NoticeCard:
    """관련 공고 한 건의 카드를 만든다. 출처로 쓴 공고에는 `cited_n`을 붙인다."""
    status, d_day = notice_status(group.apply_start, group.apply_end, today)
    return NoticeCard(
        announcement_id=group.announcement_id,
        title=group.title,
        agency=group.organization,
        category=group.category,
        status=status,
        d_day=d_day,
        apply_start=group.apply_start.isoformat() if group.apply_start else None,
        apply_end=group.apply_end.isoformat() if group.apply_end else None,
        cited_n=group.n if group.n in cited else None,
    )


def merge_groups(current: list[NoticeGroup], new: list[NoticeGroup]) -> list[NoticeGroup]:
    """공고 ID가 같은 묶음은 하나로 합친다(먼저 나온 순서 유지, 나중 값 우선).

    Args:
        current: 이미 모은 공고 묶음.
        new: 새로 찾은 공고 묶음.

    Returns:
        중복을 없앤 공고 묶음.
    """
    merged = {group.announcement_id: group for group in current}
    for group in new:
        merged[group.announcement_id] = group
    return list(merged.values())


class AskNodes:
    """두 그래프가 쓰는 노드 함수 묶음."""

    def __init__(
        self,
        retriever: NoticeRetriever,
        chat_model: BaseChatModel,
        prompts: PromptBuilder,
        search_tool: BaseTool | None = None,
    ) -> None:
        """AskNodes를 만든다.

        Args:
            retriever: 검색 객체(Qwen 검색 노드가 쓴다).
            chat_model: 채팅 모델.
            prompts: 프롬프트 빌더.
            search_tool: OpenAI 흐름의 검색 툴. Qwen 흐름에서는 `None`.
        """
        self._retriever = retriever
        self._chat_model = chat_model
        self._prompts = prompts
        self._tool = search_tool

    def prepare(self, state: AskState) -> dict[str, Any]:
        """질문 단위 값을 초기화하고 검색어를 정한다."""
        question = state["question"]
        last_question = state.get("last_question")
        search_query = f"{last_question} {question}" if last_question else question
        return {
            "search_query": search_query,
            "tool_calls": 0,
            "searched": False,
            "evidence": [],
            "related": [],
            "messages": [HumanMessage(question)],
        }

    def search(self, state: AskState) -> dict[str, Any]:
        """(Qwen) 검색어로 검색해 근거와 관련 공고를 상태에 담는다."""
        retrieval = self._retriever.retrieve(
            state["search_query"], state.get("numbering") or {}
        )
        grouping = retrieval.grouping
        return {
            "evidence": grouping.evidence,
            "related": grouping.related,
            "numbering": grouping.numbering,
            "tool_calls": 1,
            "searched": True,
        }

    def answer(self, state: AskState) -> dict[str, Any]:
        """(Qwen) 근거 글을 넣어 툴 없이 답한다."""
        history = state["messages"][:-1]  # 마지막은 방금 넣은 지금 질문이다.
        evidence_text = self._prompts.format_evidence(state["evidence"])
        messages = self._prompts.build_messages(state["question"], history, evidence_text)
        return {"messages": [self._chat_model.invoke(messages)]}

    def agent(self, state: AskState) -> dict[str, Any]:
        """(OpenAI) 툴을 부를지 답할지 정한다. 검색이 상한에 닿으면 툴 없이 답한다."""
        messages = [SystemMessage(self._prompts.system_prompt()), *state["messages"]]
        if state["tool_calls"] >= MAX_TOOL_CALLS:
            return {"messages": [self._chat_model.invoke(messages)]}
        model = self._chat_model.bind_tools([self._tool], parallel_tool_calls=False)
        result = model.invoke(messages)
        # 한 응답에 툴 호출이 여러 개여도 남은 횟수까지만 실행한다.
        remaining = MAX_TOOL_CALLS - state["tool_calls"]
        if len(result.tool_calls) > remaining:
            # 같은 id로 돌려줘 add_messages가 원본을 교체하게 한다.
            result = result.model_copy(
                update={"tool_calls": result.tool_calls[:remaining]}
            )
        return {"messages": [result]}

    def route_after_agent(self, state: AskState) -> str:
        """(OpenAI) 툴 호출이 있고 상한 미만이면 `tools`, 아니면 `assemble`."""
        last = state["messages"][-1]
        wants_tool = bool(getattr(last, "tool_calls", None))
        if wants_tool and state["tool_calls"] < MAX_TOOL_CALLS:
            return "tools"
        return "assemble"

    def collect(self, state: AskState) -> dict[str, Any]:
        """(OpenAI) 방금 실행된 툴 결과의 묶기 결과를 상태에 합친다.

        툴이 오류를 낸 메시지(artifact가 `GroupingResult`가 아님)는 건너뛴다.
        """
        results: list[GroupingResult] = []
        for message in reversed(state["messages"]):
            if not isinstance(message, ToolMessage):
                break
            if isinstance(message.artifact, GroupingResult):
                results.append(message.artifact)
        results.reverse()

        evidence = state["evidence"]
        related = state["related"]
        numbering = dict(state.get("numbering") or {})
        for grouping in results:
            evidence = merge_groups(evidence, grouping.evidence)
            related = merge_groups(related, grouping.related)
            numbering.update(grouping.numbering)
        return {
            "evidence": evidence,
            "related": related,
            "numbering": numbering,
            "tool_calls": state["tool_calls"] + len(results),
            "searched": state["searched"] or bool(results),
        }

    def assemble(self, state: AskState) -> dict[str, Any]:
        """마지막 답변으로 응답을 만들고 지금 질문을 `last_question`에 남긴다."""
        response = assemble_response(
            answer_text=state["messages"][-1].text,
            evidence=state["evidence"],
            related=state["related"],
            searched=state["searched"],
            today=today(),
            latency_ms=0,  # API 경로(작업 10)가 실제 시간으로 덮어쓴다.
        )
        return {"response": response.model_dump(), "last_question": state["question"]}
