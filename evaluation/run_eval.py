"""시연 시나리오 질문으로 서비스와 기준선을 측정한다.

같은 질문을 서비스(RAG API), GPT 단독, SQL 직접 조회에 보내고
응답을 `evaluation/results/`에 JSON으로 저장한 뒤 자동으로 셀 수 있는 지표를 출력한다.
근거 일치율은 사람이 판정하므로 여기서 계산하지 않는다.

실행(프로젝트 루트에서, DB·Qdrant·RAG 컨테이너가 떠 있어야 함):
    .venv/bin/python -m evaluation.run_eval            # 서비스, SQL
    .venv/bin/python -m evaluation.run_eval --with-gpt # GPT 단독 기준선까지 (API 사용료 발생)
"""

import argparse
import csv
import json
import os
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx
import pymysql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
QUESTIONS_PATH = ROOT / "questions.csv"
RESULTS_DIR = ROOT / "results"
RAG_URL = "http://127.0.0.1:8000/api/ask"
RAG_TIMEOUT_SECONDS = 300.0

# GPT 단독은 공고 자료 없이 질문만 보낸다. 서비스와 같은 역할 설명만 준다.
_GPT_SYSTEM = "너는 한국의 중소기업·소상공인 지원사업 공고 안내 도우미다."


@dataclass
class Question:
    """평가 질문 한 건."""

    id: str
    scenario: str
    kind: str
    session: str
    question: str
    expected_ids: list[str]
    expected_conditions: list[str]
    answer_sql: str
    demo: str


@dataclass
class Result:
    """한 질문에 대한 한 대상의 응답과 자동 판정."""

    question_id: str
    target: str
    answer: str
    answer_type: str = ""
    cited_ids: list[str] = field(default_factory=list)
    notice_ids: list[str] = field(default_factory=list)
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class QuestionSet:
    """`questions.csv`를 읽어 질문 목록을 만드는 객체."""

    def __init__(self, path: Path) -> None:
        """읽을 CSV 경로를 받는다."""
        self._path = path

    def load(self) -> list[Question]:
        """CSV의 모든 행을 질문으로 바꾼다.

        Returns:
            파일 순서대로 정렬된 질문 목록.
        """
        with self._path.open(encoding="utf-8") as f:
            return [self._to_question(row) for row in csv.DictReader(f)]

    @staticmethod
    def _to_question(row: dict[str, str]) -> Question:
        """CSV 한 행을 질문으로 바꾼다. `|`로 나눈 칸은 목록이 된다."""

        def split(value: str, sep: str) -> list[str]:
            """빈 칸은 빈 목록으로 나눈다."""
            return [v.strip() for v in value.split(sep) if v.strip()]

        return Question(
            id=row["id"],
            scenario=row["scenario"],
            kind=row["kind"],
            session=row["session"],
            question=row["question"],
            expected_ids=split(row["expected_ids"], "|"),
            expected_conditions=split(row["expected_conditions"], "|"),
            answer_sql=row["answer_sql"].strip(),
            demo=row["demo"],
        )


class RagClient:
    """서비스의 `POST /api/ask`를 부르는 객체."""

    def __init__(self, client: httpx.Client, run_tag: str) -> None:
        """HTTP 클라이언트와 이번 실행의 세션 접두어를 받는다.

        Args:
            client: 요청에 쓸 HTTP 클라이언트. 닫는 책임은 만든 쪽에 있다.
            run_tag: 실행마다 세션이 새로 시작되도록 세션 ID 앞에 붙이는 글.
        """
        self._client = client
        self._run_tag = run_tag

    def ask(self, question: Question) -> Result:
        """질문을 보내고 응답을 결과로 바꾼다.

        Raises:
            httpx.HTTPError: 서버 연결이 실패하거나 오류 상태 코드가 오면 그대로 올린다.
        """
        payload = {"question": question.question, "session_id": f"{self._run_tag}-{question.session}"}
        response = self._client.post(RAG_URL, json=payload, timeout=RAG_TIMEOUT_SECONDS)
        response.raise_for_status()
        body = response.json()
        return Result(
            question_id=question.id,
            target="rag",
            # 첫 줄 요약과 공고별 줄을 합쳐야 화면에 보이는 답 전체가 된다
            answer="\n".join([body["answer"], *body["answer_lines"]]),
            answer_type=body["answer_type"],
            cited_ids=sorted({c["announcement_id"] for c in body["citations"]}),
            notice_ids=[n["announcement_id"] for n in body["notices"]],
            latency_ms=body["latency_ms"],
        )


class SqlCounter:
    """집계 질문의 정답을 SQL로 직접 구하는 기준선."""

    def __init__(self, connection: pymysql.Connection) -> None:
        """공고 DB 연결을 받는다. 닫는 책임은 만든 쪽에 있다."""
        self._connection = connection

    def count(self, question: Question) -> Result:
        """질문에 적힌 SQL을 실행해 건수를 답으로 돌려준다."""
        started = time.perf_counter()
        with self._connection.cursor() as cursor:
            cursor.execute(question.answer_sql)
            (value,) = cursor.fetchone()
        return Result(
            question_id=question.id,
            target="sql",
            answer=f"{value}건",
            latency_ms=round((time.perf_counter() - started) * 1000),
        )


class GptAnswerer:
    """공고 자료 없이 GPT에 바로 묻는 기준선."""

    def __init__(self, model: str, api_key: str) -> None:
        """사용할 모델 이름과 API 키를 받는다."""
        from openai import OpenAI  # GPT 기준선을 돌릴 때만 필요하다

        self._client = OpenAI(api_key=api_key)
        self._model = model

    def ask(self, question: Question, history: list[dict[str, str]]) -> Result:
        """질문을 보내고 답과 토큰 수를 기록한다.

        Args:
            question: 보낼 질문.
            history: 같은 세션의 앞선 대화. 이어서 질문을 서비스와 같은 조건으로 맞추려고 쓴다.
        """
        messages = [{"role": "system", "content": _GPT_SYSTEM}, *history,
                    {"role": "user", "content": question.question}]
        started = time.perf_counter()
        response = self._client.chat.completions.create(model=self._model, messages=messages, temperature=0)
        latency_ms = round((time.perf_counter() - started) * 1000)
        answer = response.choices[0].message.content or ""
        history += [{"role": "user", "content": question.question}, {"role": "assistant", "content": answer}]
        return Result(
            question_id=question.id,
            target="gpt",
            answer=answer,
            latency_ms=latency_ms,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
        )


class Evaluation:
    """질문을 대상별로 돌리고 결과를 저장·요약하는 객체."""

    def __init__(self, questions: list[Question]) -> None:
        """평가할 질문 목록을 받는다."""
        self._questions = questions

    def run_rag(self, rag: RagClient) -> list[Result]:
        """모든 질문을 세션 순서대로 서비스에 보낸다."""
        results = []
        for q in self._questions:
            result = rag.ask(q)
            print(f"[rag] {q.id} {result.answer_type} {result.latency_ms}ms 인용={result.cited_ids}")
            results.append(result)
        return results

    def run_sql(self, counter: SqlCounter) -> list[Result]:
        """SQL 정답이 있는 질문만 SQL로 돌린다."""
        return [counter.count(q) for q in self._questions if q.answer_sql]

    def run_gpt(self, gpt: GptAnswerer) -> list[Result]:
        """모든 질문을 GPT에 보낸다. 같은 세션은 앞선 대화를 이어 준다."""
        histories: dict[str, list[dict[str, str]]] = {}
        results = []
        for q in self._questions:
            result = gpt.ask(q, histories.setdefault(q.session, []))
            print(f"[gpt] {q.id} {result.latency_ms}ms 토큰={result.input_tokens}+{result.output_tokens}")
            results.append(result)
        return results

    def summarize(self, results: list[Result]) -> dict[str, object]:
        """자동으로 셀 수 있는 지표를 계산한다.

        Returns:
            자연어 검색 정답률(M1), 근거 없음 처리율, 잘못된 거절 수, 응답 시간 중앙값 등.
        """
        by_key = {(r.target, r.question_id): r for r in results}
        find_qs = [q for q in self._questions if q.kind in ("find", "follow_up") and q.expected_ids]
        no_answer_qs = [q for q in self._questions if q.kind == "no_answer"]

        def hit(target: str, q: Question, ids_of: str) -> bool | None:
            """대상의 응답에 정답 공고가 하나라도 있으면 참. 측정하지 않았으면 None."""
            r = by_key.get((target, q.id))
            if r is None:
                return None
            return bool(set(getattr(r, ids_of)) & set(q.expected_ids))

        rag = [r for r in results if r.target == "rag"]
        summary: dict[str, object] = {
            "m1_rag_cited": [q.id for q in find_qs if hit("rag", q, "cited_ids")],
            "m1_rag_notices": [q.id for q in find_qs if hit("rag", q, "notice_ids")],
            "m1_total": [q.id for q in find_qs],
            "no_answer_ok": [q.id for q in no_answer_qs
                             if by_key.get(("rag", q.id)) and by_key[("rag", q.id)].answer_type == "no_answer"],
            "no_answer_total": [q.id for q in no_answer_qs],
            "false_refusals": [q.id for q in find_qs
                               if by_key.get(("rag", q.id)) and by_key[("rag", q.id)].answer_type == "no_answer"],
            "rag_latency_median_ms": statistics.median(r.latency_ms for r in rag) if rag else None,
        }
        gpt = [r for r in results if r.target == "gpt"]
        if gpt:
            summary["gpt_tokens_mean"] = {
                "input": statistics.mean(r.input_tokens for r in gpt),
                "output": statistics.mean(r.output_tokens for r in gpt),
            }
        return summary


def _connect_db() -> pymysql.Connection:
    """`.env`의 접속 정보로 호스트에 열린 공고 DB에 연결한다."""
    return pymysql.connect(
        host=os.environ.get("EVAL_DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("EVAL_DB_PORT", "3380")),
        user="manager",
        password=os.environ["DB_PASSWORD"],
        database="support_rag",
        charset="utf8mb4",
    )


def _save(name: str, results: list[Result]) -> None:
    """결과를 `results/<name>.json`에 저장한다."""
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    path.write_text(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    """질문을 대상별로 돌려 결과를 저장하고 요약을 출력한다.

    Returns:
        프로세스 종료 코드. 정상 종료면 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--with-gpt", action="store_true", help="GPT 단독 기준선도 돌린다 (API 사용료 발생)")
    args = parser.parse_args()
    load_dotenv(ROOT.parent / ".env")

    evaluation = Evaluation(QuestionSet(QUESTIONS_PATH).load())
    results: list[Result] = []

    connection = _connect_db()
    try:
        sql = evaluation.run_sql(SqlCounter(connection))
    finally:
        connection.close()
    _save("sql", sql)
    results += sql

    with httpx.Client() as client:
        rag = evaluation.run_rag(RagClient(client, run_tag=f"eval-{int(time.time())}"))
    _save("rag", rag)
    results += rag

    if args.with_gpt:
        gpt = evaluation.run_gpt(GptAnswerer(os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), os.environ["OPENAI_API_KEY"]))
        _save("gpt", gpt)
        results += gpt

    summary = evaluation.summarize(results)
    (RESULTS_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
