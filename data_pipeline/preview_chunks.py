"""DB에 저장된 정규화 결과와 청크(조각)를 웹 페이지(HTML) 한 장으로 만들어 눈으로 확인합니다.

실행: python preview_chunks.py                        (첨부가 있는 공고 5건을 무작위로 골라 보여 줌)
      python preview_chunks.py --ids PBLN_000000000128100 PBLN_000000000117972   (보고 싶은 공고 지정)
      python preview_chunks.py --count 10              (10건 보기)

결과: data/previews/chunks_<시각>.html 파일이 생깁니다. 더블클릭하면 브라우저로 열립니다.

[페이지에서 볼 수 있는 것]
  - 맨 위: 전체 숫자 요약(조각 수, 출처별 개수 등)
  - 공고마다: 정규화 결과(신청기간 종류·마감일, 지역, 변경공고 여부, 가려진 문의처)
  - 그 아래: 조각 카드들(순번, 섹션 제목, 쪽 번호, 글/표 종류, 글자 수, 머리표와 본문)

[개인정보] DB에서 "가려진 값"(contact_masked, document_chunks.content)만 읽습니다.
           원본 문의처(contact)나 원본 공고문(content_md)은 읽지 않습니다.
           그래도 data/ 폴더는 Git에 올리지 않도록 설정되어 있습니다.
"""
import argparse
import html
import os
import random
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# 신청기간 종류(period_type)를 사람이 읽는 말로 바꾸는 표
PERIOD_NAMES = {
    'fixed': '날짜 범위', 'until_budget': '예산 소진시까지', 'always': '상시',
    'until_filled': '모집 완료시', 'first_come': '선착순', 'varies': '세부사업별 상이',
    'tbd': '추후 공지', 'unknown': '알 수 없음',
}

# 페이지 모양(색·글꼴·여백). 내용과는 관계없습니다.
STYLE = """
body { font-family: -apple-system, 'Apple SD Gothic Neo', sans-serif; margin: 0; background: #f6f7f9; color: #1d2330; }
main { max-width: 1000px; margin: 0 auto; padding: 32px 20px 80px; }
h1 { font-size: 24px; margin: 0 0 4px; } .sub { color: #5b6475; margin-bottom: 24px; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 32px; }
.stat { background: #fff; border: 1px solid #e3e6ec; border-radius: 10px; padding: 12px 14px; }
.stat b { display: block; font-size: 22px; } .stat span { color: #5b6475; font-size: 13px; }
section.ann { background: #fff; border: 1px solid #e3e6ec; border-radius: 12px; padding: 20px; margin-bottom: 28px; }
section.ann h2 { font-size: 18px; margin: 0 0 12px; }
table.meta { border-collapse: collapse; width: 100%; margin-bottom: 16px; font-size: 14px; }
table.meta th { text-align: left; width: 150px; color: #5b6475; font-weight: 500; padding: 4px 8px 4px 0; vertical-align: top; }
table.meta td { padding: 4px 0; }
.chunk { border: 1px solid #e3e6ec; border-left: 4px solid #3b6fd8; border-radius: 8px; padding: 10px 12px; margin: 10px 0; }
.chunk.table { border-left-color: #1f9d74; } .chunk.api_summary { border-left-color: #c07a12; background: #fffaf1; }
.tags { font-size: 12px; color: #5b6475; margin-bottom: 6px; display: flex; flex-wrap: wrap; gap: 6px; }
.tag { background: #eef1f6; border-radius: 4px; padding: 1px 6px; }
.head { font-weight: 600; font-size: 13px; color: #3b4a66; margin-bottom: 4px; }
pre { white-space: pre-wrap; word-break: break-all; font-size: 13px; line-height: 1.55; margin: 0; font-family: inherit; }
.legend { font-size: 13px; color: #5b6475; margin-bottom: 20px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin: 0 4px 0 12px; }
"""


def esc(value):
    """HTML에 글자를 안전하게 넣습니다(<, > 같은 기호가 태그로 오해받지 않게)."""
    return html.escape('' if value is None else str(value))


def main():
    import pymysql
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--ids', nargs='*', help='보고 싶은 공고 ID들')
    parser.add_argument('--count', type=int, default=5, help='무작위로 고를 공고 수(기본 5)')
    args = parser.parse_args()

    load_dotenv(root / '.env')
    password = os.getenv('DB_PASSWORD')
    if not password:
        raise ValueError('DB_PASSWORD 설정이 없습니다.')
    conn = pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=password,
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cur:
            # 1) 전체 숫자 요약
            cur.execute("SELECT COUNT(*) n, SUM(source_type='attachment') att, SUM(source_type='api_summary') api, "
                        "SUM(chunk_type='table') tbl, ROUND(AVG(char_len)) avg_len FROM document_chunks")
            s = cur.fetchone()
            cur.execute('SELECT COUNT(*) n FROM announcement_regions')
            region_rows = cur.fetchone()['n']
            # 오늘 신청 가능한 공고: 날짜가 있으면 "시작일 <= 오늘 <= 마감일", 날짜가 없으면(예산 소진 등) 가능으로 봄
            # (check_normalize.sql 2번과 같은 규칙. 거기서는 시연 기준일 2026-12-14를 씁니다.)
            today = datetime.now(ZoneInfo('Asia/Seoul')).date()
            cur.execute("SELECT COUNT(*) n FROM announcements WHERE "
                        "(period_type='fixed' AND %s BETWEEN COALESCE(apply_start, '1900-01-01') AND apply_end) "
                        "OR period_type IN ('until_budget','always','first_come','until_filled','varies','tbd')", (today,))
            open_now = cur.fetchone()['n']

            # 2) 보여 줄 공고 고르기: 지정한 ID, 없으면 첨부 조각이 있는 공고 중 무작위
            if args.ids:
                ids = args.ids
            else:
                cur.execute("SELECT DISTINCT announcement_id FROM document_chunks WHERE source_type='attachment'")
                pool = [r['announcement_id'] for r in cur.fetchall()]
                ids = random.sample(pool, min(args.count, len(pool)))

            sections = []
            for aid in ids:
                # 정규화 결과(가려진 문의처만 읽음)
                cur.execute('SELECT announcement_id, title, application_period_raw, period_type, apply_start, apply_end, '
                            'notice_kind, revision_type, supersedes_id, contact_masked, source_url '
                            'FROM announcements WHERE announcement_id=%s', (aid,))
                a = cur.fetchone()
                if not a:
                    continue
                cur.execute('SELECT region, source FROM announcement_regions WHERE announcement_id=%s ORDER BY region', (aid,))
                regions = ', '.join(f"{r['region']}({r['source']})" for r in cur.fetchall())
                # 조각: 사업개요 먼저, 그다음 첨부 조각 순서대로
                cur.execute('SELECT seq, source_type, chunk_type, section_title, page_no, char_len, embed_text '
                            'FROM document_chunks WHERE announcement_id=%s '
                            "ORDER BY source_type='attachment', document_id, seq", (aid,))
                chunks = cur.fetchall()
                sections.append(render_announcement(a, regions, chunks))
    finally:
        conn.close()

    now = datetime.now(ZoneInfo('Asia/Seoul'))
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>청크 미리보기 {now:%m/%d %H:%M}</title><style>{STYLE}</style></head>
<body><main>
<h1>정규화·청크 미리보기</h1>
<div class="sub">{now:%Y-%m-%d %H:%M} 기준 · DB support_rag · 문의처 칸은 참고용 가린 값(contact_masked), 조각은 원문</div>
<div class="stats">
  <div class="stat"><b>{s['n']:,}</b><span>전체 조각</span></div>
  <div class="stat"><b>{int(s['att']):,}</b><span>첨부 본문 조각</span></div>
  <div class="stat"><b>{int(s['api']):,}</b><span>사업개요 조각(공고당 1개)</span></div>
  <div class="stat"><b>{int(s['tbl']):,}</b><span>표 위주 조각</span></div>
  <div class="stat"><b>{int(s['avg_len']):,}자</b><span>조각 평균 길이</span></div>
  <div class="stat"><b>{region_rows:,}</b><span>공고-지역 행</span></div>
  <div class="stat"><b>{open_now:,}</b><span>{now:%m/%d} 기준 신청 가능 공고</span></div>
</div>
<div class="legend">조각 색:<i style="background:#c07a12"></i>사업개요(API)<i style="background:#3b6fd8"></i>첨부 글<i style="background:#1f9d74"></i>첨부 표
 · 각 조각의 굵은 첫 줄이 "머리표"(임베딩에 함께 들어가는 '공고: 공고명 | 섹션: 섹션 제목')입니다.</div>
{''.join(sections)}
</main></body></html>"""

    out_dir = root / 'data' / 'previews'
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f'chunks_{now:%Y%m%d_%H%M%S}.html'
    out.write_text(page, encoding='utf-8')
    print(f'미리보기 파일: {out}')
    print(f'보여 준 공고: {len(sections)}건')


def render_announcement(a, regions, chunks):
    """공고 한 건(정규화 결과 + 조각 카드들)을 HTML로 만듭니다."""
    period = PERIOD_NAMES.get(a['period_type'], a['period_type'])
    if a['apply_end']:
        period += f" ({a['apply_start'] or '?'} ~ {a['apply_end']})"
    revision = '일반 공고'
    if a['notice_kind'] == 'revision':
        revision = f"{a['revision_type']} 공고" + (f" → 원래 공고 {a['supersedes_id']}" if a['supersedes_id'] else '')
    cards = []
    for c in chunks:
        head, _, body = c['embed_text'].partition('\n')   # 첫 줄 = 머리표, 나머지 = 본문
        tags = [f"#{c['seq']}", '사업개요(API)' if c['source_type'] == 'api_summary' else '첨부',
                '표' if c['chunk_type'] == 'table' else '글', f"{c['char_len']}자"]
        if c['page_no']:
            tags.append(f"{c['page_no']}쪽")
        if c['section_title']:
            tags.append(f"섹션: {c['section_title']}")
        css = 'api_summary' if c['source_type'] == 'api_summary' else c['chunk_type']
        cards.append(f"""<div class="chunk {css}"><div class="tags">{''.join(f'<span class="tag">{esc(t)}</span>' for t in tags)}</div>
<div class="head">{esc(head)}</div><pre>{esc(body)}</pre></div>""")
    return f"""<section class="ann"><h2>{esc(a['title'])}</h2>
<table class="meta">
<tr><th>공고 ID</th><td>{esc(a['announcement_id'])}</td></tr>
<tr><th>신청기간 원문</th><td>{esc(a['application_period_raw'])}</td></tr>
<tr><th>정리된 신청기간</th><td>{esc(period)}</td></tr>
<tr><th>지역(출처)</th><td>{esc(regions)}</td></tr>
<tr><th>변경 여부</th><td>{esc(revision)}</td></tr>
<tr><th>문의처(가림)</th><td>{esc(a['contact_masked'])}</td></tr>
<tr><th>조각 수</th><td>{len(chunks)}개</td></tr>
</table>
{''.join(cards)}
</section>"""


if __name__ == '__main__':
    try:
        main()
    except ImportError as exc:
        print(f'패키지가 없습니다: {exc}. 가상환경(.venv)을 켰는지 확인하세요.', file=sys.stderr)
        sys.exit(1)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f'{type(exc).__name__}: {getattr(exc, "args", [""])[0]}', file=sys.stderr)
        sys.exit(1)
