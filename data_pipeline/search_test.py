"""임베딩이 제대로 됐는지 예시 질문으로 의미 검색을 시험합니다(검색 담당 팀원에게 보여 줄 견본).

실행: python search_test.py                     (기본 예시 질문 5개)
      python search_test.py "청년 채용하면 받을 수 있는 지원금"   (직접 질문)
      python search_test.py --region 경북 "소상공인 보험료 지원"    (지역 필터 + 의미 검색)

[보는 법]
  질문마다 뜻이 가장 가까운 조각 5개를 보여 줍니다.
  dist(거리)는 0에 가까울수록 뜻이 비슷합니다(코사인 거리: 0 = 같은 방향, 1 = 무관, 2 = 반대).

[역할 나누기 시연] (과제 B2: 수치·필터는 SQL, 의미는 RAG)
  --region 옵션은 지역을 SQL로 먼저 정확히 거른 뒤(announcement_regions),
  남은 조각 안에서만 뜻이 가까운 것을 찾습니다.
"""
import argparse
import os
import sys
import time
from pathlib import Path

from embedding import MODEL_NAME, embed_query, get_model, to_vector_text

EXAMPLES = [
    '청년을 새로 채용한 중소기업이 받을 수 있는 지원금',
    '소상공인 대출 이자나 보증 지원',
    '해외 전시회 참가 비용 지원',
    '온라인 쇼핑몰 입점이나 라이브커머스 지원',
    '연구개발 과제 신청 자격',
]


def search(cur, question, region=None, k=5):
    """질문 하나로 뜻이 가까운 조각 k개를 찾습니다."""
    vec = to_vector_text(embed_query(question))
    # 마감된 공고(is_active = 0)는 검색에서 뺍니다. 지우지 않고 표시만 해 두었기 때문입니다.
    where, params = 'WHERE a.is_active = 1', [vec]
    if region:
        # SQL이 잘하는 일: 지역 조건으로 정확히 거르기 (전국 공고는 항상 포함)
        where += (' AND c.announcement_id IN (SELECT announcement_id FROM announcement_regions '
                  'WHERE region IN (%s, \'전국\'))')
        params.append(region)
    params.append(k)
    cur.execute(
        'SELECT a.title, c.source_type, c.section_title, LEFT(c.content, 90) AS preview, '
        '       VEC_DISTANCE_COSINE(e.embedding, VEC_FromText(%s)) AS dist '
        'FROM chunk_embeddings e '
        'JOIN document_chunks c ON c.chunk_id = e.chunk_id '
        'JOIN announcements a ON a.announcement_id = c.announcement_id '
        f'{where} ORDER BY dist LIMIT %s', params)
    return cur.fetchall()


def main():
    import pymysql
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('questions', nargs='*', help='질문(없으면 예시 5개)')
    parser.add_argument('--region', help='지역 필터 예: 경북')
    args = parser.parse_args()

    load_dotenv(root / '.env')
    conn = pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=os.getenv('DB_PASSWORD'),
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=True, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)
    get_model()   # 모델을 먼저 불러 두어 질문별 시간에 불러오는 시간이 섞이지 않게 합니다.
    print(f'모델: {MODEL_NAME}\n')
    try:
        with conn.cursor() as cur:
            for q in args.questions or EXAMPLES:
                started = time.time()
                rows = search(cur, q, args.region)
                ms = (time.time() - started) * 1000
                print(f"■ 질문: {q}" + (f"  (지역: {args.region}+전국)" if args.region else '') + f"  [{ms:.0f}ms]")
                for i, r in enumerate(rows, 1):
                    src = '사업개요' if r['source_type'] == 'api_summary' else '첨부'
                    preview = ' '.join((r['preview'] or '').split())
                    print(f"  {i}. dist={r['dist']:.3f} | {r['title'][:45]} | {src} · {r['section_title'] or '-'}")
                    print(f"     {preview}")
                print()
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        main()
    except ImportError as exc:
        print(f'패키지가 없습니다: {exc}. 가상환경(.venv)을 켰는지 확인하세요.', file=sys.stderr)
        sys.exit(1)
