"""프롬프트와 근거 글을 만드는 모듈."""

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from rag_service.grouping import NoticeGroup

_SYSTEM_PROMPT = """\
너는 지원사업 공고 안내 도우미다. 검색으로 찾은 근거만 써서 답한다.

규칙:
1. 검색으로 찾은 근거만 써서 답한다.
2. 문장마다 끝에 근거 번호 [n]을 단다. 근거에 없는 내용은 쓰지 않는다.
3. 근거가 질문에 직접 답하지 않으면 NO_EVIDENCE 한 단어만 답한다.
   검색은 질문과 상관없어도 늘 공고를 돌려준다. 근거를 쓰기 전에, 그 근거가 질문에 대한 답인지 먼저 판단한다.
   다음은 모두 NO_EVIDENCE다.
   - 앞으로의 공고 예측, 일반 상식, 공고에 없는 제도에 대한 질문
   - 질문과 상관없는 공고의 마감일·지원 내용으로 대신 답하게 되는 경우
   - 질문이 찾는 지원(예: 가맹비 지원)이 근거에 없고 비슷한 단어만 있는 경우
4. 공고 건수·합계를 묻는 질문에는 근거 공고를 세어 답하지 않는다. 근거는 일부 공고뿐이라 숫자가 틀린다. NO_EVIDENCE로 답한다.
5. "우리 회사도 신청할 수 있나?" 같은 자격 질문에는 단정하지 않는다. 공고에 적힌 조건을 나열하고, 최종 자격은 원문에서 확인하라고 덧붙인다.

답변 형식:
첫 줄에 요약 한 문장을 쓴다. 이어서 공고별로 "- "로 시작하는 줄을 쓴다.

예시 1 (근거가 질문에 답하는 경우):
질문: 소상공인이 받을 수 있는 지원 있어?
관련 공고는 2건입니다.
- ○○ 지원사업: 대상은 업력 7년 이내 소상공인입니다. [1]
- △△ 지원사업: 신청은 12/31까지입니다. [2]

예시 2 (근거가 질문에 답하지 않는 경우):
질문: 내년에 어떤 공고가 나올지 예측해줘
NO_EVIDENCE

예시 3 (건수를 묻는 경우):
질문: 접수 중인 공고 몇 건이야?
NO_EVIDENCE
"""


class PromptBuilder:
    """시스템 프롬프트, 근거 글, 대화 메시지를 만드는 객체."""

    def system_prompt(self) -> str:
        """시스템 프롬프트(설계서 6.1 규칙과 6.2 답변 형식)를 돌려준다.

        Returns:
            시스템 프롬프트 글.
        """
        return _SYSTEM_PROMPT

    def format_evidence(self, groups: list[NoticeGroup]) -> str:
        """근거 공고를 근거 글(설계서 6.3)로 만든다.

        Args:
            groups: 번호가 있는 근거 공고.

        Returns:
            공고마다 제목 줄과 청크 줄로 이루어진 글.
        """
        lines: list[str] = []
        for group in groups:
            lines.append(self._format_header(group))
            for hit in group.hits:
                section = hit.section_title or "본문"
                page = f" ({hit.page_no}쪽)" if hit.page_no is not None else ""
                lines.append(f"  - {section}{page}: {hit.content}")
        return "\n".join(lines)

    def build_messages(
        self, question: str, history: list[BaseMessage], evidence_text: str
    ) -> list[BaseMessage]:
        """Qwen 흐름용 메시지 목록을 만든다.

        Args:
            question: 지금 질문.
            history: 앞 대화 메시지.
            evidence_text: 근거 글.

        Returns:
            시스템 메시지, 앞 대화, 근거와 질문을 담은 마지막 사용자 메시지.
        """
        human = HumanMessage(f"근거:\n{evidence_text}\n\n질문: {question}")
        return [SystemMessage(self.system_prompt()), *history, human]

    @staticmethod
    def _format_header(group: NoticeGroup) -> str:
        """공고 한 건의 제목 줄을 만든다."""
        deadline = (
            f"마감 {group.apply_end.isoformat()}" if group.apply_end else "마감 없음"
        )
        detail = f"{group.organization} · {deadline}" if group.organization else deadline
        return f"[{group.n}] {group.title} ({detail})"
