"""증분 갱신 "버튼": 최신 공고를 받아 와서 수집부터 임베딩까지 한 번에 반영합니다.

실행: python update_all.py            (최신 공고 12건)
      python update_all.py --count 30 (최신 30건: 오랜만에 실행해서 새 공고가 많을 때)

[비유로 이해하기]
  지금까지는 수집 → 적재 → 변환 → 정규화 → 청킹 → 임베딩을 하나씩 따로 실행했습니다.
  이 파일은 그 6단계를 순서대로 대신 눌러 주는 "지휘자"입니다.
  각 단계는 이미 "다시 실행해도 안전하고, 바뀐 것만 처리"하도록 만들어져 있어서,
  지휘자는 순서대로 부르고 결과 숫자만 모아 요약합니다.

[단계]
  1. 수집   collect_bizinfo.py --limit 12      API는 최신 공고부터 주므로 "최신 12건"
  2. 적재   load_bizinfo.py --run-dir <방금 폴더>  공고 ID 기준으로 새 공고는 추가, 기존 공고는 덮어쓰기
  3. 변환   process_documents.py --announcements <받은 공고들>
            받아 온 공고의 대표 공고문(PDF·HWPX) 중 아직 변환 안 한 것만 Markdown으로 변환
  4. 정규화 normalize_announcements.py          날짜·지역·변경공고 정리 + 마감 표시(is_active)
  5. 청킹   chunk_documents.py                  바뀐 조각만 저장
  6. 임베딩 embed_chunks.py                     지문이 바뀐 조각만 다시 임베딩

[신규·변경·그대로 판단 기준]
  - 신규  : 적재 전 DB에 없던 공고 ID
  - 변경  : 있던 공고인데 정규화 후 지문(content_hash)이 달라짐(제목·사업개요·기간·문의처 등이 바뀜)
  - 그대로: 있던 공고이고 지문도 같음
  - 마감  : 마감일이 오늘보다 지나 이번에 is_active가 1 -> 0으로 바뀐 공고(지우지 않음)

[중간에 실패하면]
  그 단계에서 멈추고 무엇이 실패했는지 알려 줍니다. 앞 단계 결과는 DB에 남아 있고,
  모든 단계가 재실행에 안전하므로 원인을 고친 뒤 버튼을 다시 누르면 됩니다.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable   # 지금 실행 중인 파이썬(.venv)을 그대로 씁니다.


# ---------------------------------------------------------------------------
# 도우미 함수
# ---------------------------------------------------------------------------
def last_json(text):
    """프로그램 출력에서 마지막 JSON 덩어리({ ... })를 꺼내 사전(dict)으로 바꿉니다.

    각 단계 프로그램은 끝에 결과를 JSON으로 출력합니다. 그 숫자를 요약에 쓰려고 읽습니다.
    """
    lines = text.splitlines()
    ends = [i for i, line in enumerate(lines) if line == '}']
    starts = [i for i, line in enumerate(lines) if line == '{']
    if not ends or not starts:
        return {}
    end = ends[-1]
    start = max(i for i in starts if i < end)
    try:
        return json.loads('\n'.join(lines[start:end + 1]))
    except ValueError:
        return {}


def run_step(number, name, args):
    """단계 하나를 실행합니다. 성공하면 (출력, 걸린 초)를 돌려주고, 실패하면 멈춥니다."""
    print(f'\n[{number}/6] {name} ...', flush=True)
    started = time.time()
    result = subprocess.run([PYTHON, *args], cwd=ROOT, capture_output=True, text=True)
    seconds = time.time() - started
    if result.returncode != 0:
        # 오류 메시지의 마지막 몇 줄만 보여 줍니다(각 프로그램이 이미 비밀번호·본문을 빼고 출력함).
        tail = '\n'.join((result.stderr or result.stdout).strip().splitlines()[-5:])
        raise StepFailed(f'{number}단계({name}) 실패 ({seconds:.0f}초)\n{tail}')
    print(f'      완료 ({seconds:.0f}초)', flush=True)
    return result.stdout, seconds


class StepFailed(Exception):
    """어느 단계가 실패했는지 알리기 위한 오류"""


def connect():
    import pymysql
    return pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=os.getenv('DB_PASSWORD'),
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=True, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)


def snapshot(ids):
    """지정한 공고들의 지금 상태(있는지, 지문)와 전체 마감 공고 목록을 읽어 둡니다(비교용)."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            hashes = {}
            if ids:
                cur.execute('SELECT announcement_id, content_hash FROM announcements WHERE announcement_id IN ('
                            + ','.join(['%s'] * len(ids)) + ')', list(ids))
                hashes = {r['announcement_id']: r['content_hash'] for r in cur.fetchall()}
            cur.execute("SELECT COUNT(*) AS n FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                        "AND TABLE_NAME = 'announcements' AND COLUMN_NAME = 'is_active'")
            closed = set()
            if cur.fetchone()['n']:
                cur.execute('SELECT announcement_id FROM announcements WHERE is_active = 0')
                closed = {r['announcement_id'] for r in cur.fetchall()}
            cur.execute('SELECT COUNT(*) AS n FROM announcements')
            total = cur.fetchone()['n']
        return hashes, closed, total
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 전체 흐름
# ---------------------------------------------------------------------------
def main():
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--count', type=int, default=12, help='받아 올 최신 공고 수(기본 12)')
    args = parser.parse_args()
    if not 1 <= args.count <= 100:
        parser.error('--count는 1~100 사이여야 합니다(변환 단계의 1회 최대 100개 규칙).')
    load_dotenv(ROOT / '.env')

    # 버튼을 두 번 연달아 눌러도 동시에 두 번 돌지 않도록 잠금을 겁니다.
    runs = ROOT / 'data' / 'update_runs'
    runs.mkdir(parents=True, exist_ok=True)
    lock = (runs / 'update.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise StepFailed('이미 갱신이 실행 중입니다. 끝난 뒤 다시 눌러 주세요.')

    started = time.time()
    now = datetime.now(ZoneInfo('Asia/Seoul'))
    report = {'started_at': now.isoformat(timespec='seconds'), 'count_requested': args.count, 'steps': {}}
    print(f'증분 갱신 시작: 최신 공고 {args.count}건 ({now:%Y-%m-%d %H:%M})', flush=True)

    # 1. 수집: 출력 마지막 줄 '저장 위치: <폴더>'에서 이번 수집 폴더를 알아냅니다.
    out, sec = run_step(1, '수집(API 최신 공고)', ['collect_bizinfo.py', '--limit', str(args.count)])
    run_dir = Path([l for l in out.splitlines() if l.startswith('저장 위치:')][-1].split(':', 1)[1].strip())
    import csv
    with (run_dir / 'announcements.csv').open(encoding='utf-8-sig', newline='') as f:
        fetched = [r['announcement_id'] for r in csv.DictReader(f)]
    report['steps']['collect'] = {'seconds': round(sec, 1), 'run_dir': run_dir.name, 'fetched': len(fetched)}

    # 적재 전 상태를 기억해 둡니다(신규·변경 판단용).
    before_hash, before_closed, before_total = snapshot(fetched)
    new_ids = [a for a in fetched if a not in before_hash]

    # 2. 적재
    out, sec = run_step(2, '적재(DB에 저장)', ['load_bizinfo.py', '--run-dir', str(run_dir)])
    report['steps']['load'] = {'seconds': round(sec, 1)}

    # 3. 변환: 받아 온 공고의 대표 공고문 중 아직 변환 안 된 것만(이미 변환한 것은 자동으로 건너뜀)
    out, sec = run_step(3, '공고문 변환(새 문서만)',
                        ['process_documents.py', '--limit', str(len(fetched)), '--announcements', *fetched])
    conv = last_json(out)
    report['steps']['convert'] = {'seconds': round(sec, 1), 'selected': conv.get('selected_count', 0),
                                  'status': conv.get('status_counts', {})}

    # 4. 정규화
    out, sec = run_step(4, '정규화(날짜·지역·변경공고·마감 표시)', ['normalize_announcements.py'])
    norm = last_json(out)
    report['steps']['normalize'] = {'seconds': round(sec, 1), 'active': norm.get('active'), 'closed': norm.get('closed')}

    # 5. 청킹
    out, sec = run_step(5, '청킹(바뀐 조각만 저장)', ['chunk_documents.py'])
    chunk = last_json(out)
    report['steps']['chunk'] = {'seconds': round(sec, 1), 'total': chunk.get('chunks_total'),
                                'changes': chunk.get('changes', {})}

    # 6. 임베딩
    out, sec = run_step(6, '임베딩(바뀐 조각만)', ['embed_chunks.py'])
    emb = last_json(out)
    report['steps']['embed'] = {'seconds': round(sec, 1), 'embedded_now': emb.get('embedded_now', 0),
                                'remaining': emb.get('remaining', 0)}

    # 신규·변경·그대로·마감 집계
    after_hash, after_closed, after_total = snapshot(fetched)
    changed = [a for a in fetched if a in before_hash and before_hash[a] != after_hash.get(a)]
    unchanged = [a for a in fetched if a in before_hash and before_hash[a] == after_hash.get(a)]
    newly_closed = sorted(after_closed - before_closed)
    report['result'] = {
        'new': len(new_ids), 'changed': len(changed), 'unchanged': len(unchanged),
        'newly_closed': len(newly_closed), 'announcements_total': after_total,
        'new_ids': new_ids, 'changed_ids': changed, 'newly_closed_ids': newly_closed,
    }
    report['total_seconds'] = round(time.time() - started, 1)
    if fetched and len(new_ids) == len(fetched):
        # 받은 공고가 전부 새 공고면, 그 사이 더 많은 공고가 올라왔을 수 있습니다.
        report['warning'] = (f'받아 온 {len(fetched)}건이 모두 새 공고입니다. 그 사이 더 많은 공고가 올라왔을 수 있으니 '
                             f'--count를 늘려 한 번 더 실행해 보세요.')

    # 실행 기록 저장
    out_dir = runs / now.strftime('%Y%m%d_%H%M%S')
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # 사람이 읽기 쉬운 요약
    r, s = report['result'], report['steps']
    ch = s['chunk']['changes']
    print('\n========== 갱신 결과 ==========')
    print(f"받아 온 공고 {len(fetched)}건 → 신규 {r['new']} / 변경 {r['changed']} / 그대로 {r['unchanged']}")
    print(f"새로 마감 표시 {r['newly_closed']}건 (전체 공고 {after_total:,}건 중 진행 중 {s['normalize']['active']:,}건)")
    print(f"공고문 변환 {s['convert']['selected']}개 {s['convert']['status'] or ''}")
    print(f"조각: 신규 {ch.get('new', 0)} / 변경 {ch.get('changed', 0)} / 삭제 {ch.get('deleted', 0)} / 그대로 {ch.get('unchanged', 0)}")
    print(f"임베딩: 이번에 {s['embed']['embedded_now']}개, 남은 것 {s['embed']['remaining']}개")
    print(f"걸린 시간 {report['total_seconds']:.0f}초 · 기록: {out_dir}")
    if report.get('warning'):
        print(f"[알림] {report['warning']}")
    lock.close()


if __name__ == '__main__':
    try:
        main()
    except StepFailed as exc:
        print(f'\n[갱신 중단] {exc}\n원인을 확인한 뒤 다시 실행하세요. 이미 끝난 단계는 다시 해도 안전합니다.', file=sys.stderr)
        sys.exit(1)
    except ImportError as exc:
        print(f'패키지가 없습니다: {exc}. 가상환경(.venv)을 켰는지 확인하세요.', file=sys.stderr)
        sys.exit(1)
