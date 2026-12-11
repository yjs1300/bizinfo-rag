"""공유 범위(in_scope) 공고를 정합니다.

규칙: 대표 공고문이 PDF·HWPX이고, 대표 공고문 다운로드·변환에 실패하지 않은 공고 중
      공고 ID가 큰 순서(= 최근 등록 순)로 N건(기본 100건).
      (2026-12-11: 최신 100건 중 대표 공고문 파일이 깨진 2건을 빼고, 바로 다음으로 오래된 2건을 넣은 결과와 같습니다.)

실행:
  python set_scope.py --dry-run   # 어떤 공고가 들어가는지 숫자만 확인(DB는 안 바뀜)
  python set_scope.py             # 실제로 in_scope 칸에 표시
결과 목록: data/scope/scope_<시각>.json

주의: 갱신 버튼(update_all.py)으로 새 공고가 들어온 뒤 다시 실행하면 범위가 최신 공고 쪽으로 옮겨갑니다.
      범위를 고정하려면 다시 실행하지 마세요.
"""
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pymysql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

# 대표 공고문이 이 상태이면 "파일이 깨져 쓸 수 없는 공고"로 보고 범위에서 뺍니다.
FAILED = ('download_failed', 'parse_failed')

PICK_SQL = """
    SELECT a.announcement_id, a.title
    FROM announcements a
    JOIN documents d ON d.announcement_id = a.announcement_id AND d.role = 'primary'
    WHERE d.format IN ('pdf', 'hwpx') AND d.status NOT IN %s
    ORDER BY a.announcement_id DESC
    LIMIT %s
"""


def connect():
    return pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=os.environ['DB_PASSWORD'],
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=False, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--count', type=int, default=100, help='범위에 넣을 공고 수(기본 100)')
    parser.add_argument('--dry-run', action='store_true', help='DB를 바꾸지 않고 결과만 보기')
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SET SESSION lock_wait_timeout = 30')
            cur.execute('SET SESSION innodb_lock_wait_timeout = 30')
            # 칸이 없으면 만듭니다(재실행 안전).
            for stmt in (ROOT / 'schema_v5_scope.sql').read_text(encoding='utf-8').split(';'):
                body = '\n'.join(l for l in stmt.splitlines() if not l.strip().startswith('--')).strip()
                if body:
                    cur.execute(body)
            cur.execute(PICK_SQL, (FAILED, args.count))
            picked = cur.fetchall()
            ids = [r['announcement_id'] for r in picked]
            cur.execute('SELECT announcement_id FROM announcements WHERE in_scope = 1')
            before = {r['announcement_id'] for r in cur.fetchall()}
            report = {
                'checked_at': datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
                'rule': f'대표 공고문 PDF·HWPX, 상태가 {FAILED} 아님, 공고 ID 큰 순 {args.count}건',
                'count': len(ids),
                'newest': ids[0] if ids else None, 'oldest': ids[-1] if ids else None,
                'added': len(set(ids) - before), 'removed': len(before - set(ids)),
                'dry_run': args.dry_run,
            }
            if not args.dry_run:
                # 한 번에(트랜잭션) 전부 0으로 돌린 뒤 고른 공고만 1로 표시합니다.
                cur.execute('UPDATE announcements SET in_scope = 0 WHERE in_scope = 1')
                cur.execute('UPDATE announcements SET in_scope = 1 WHERE announcement_id IN %s', (ids,))
                conn.commit()
                out = ROOT / 'data' / 'scope'
                out.mkdir(parents=True, exist_ok=True)
                path = out / f"scope_{datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M%S')}.json"
                path.write_text(json.dumps({**report, 'announcements': picked}, ensure_ascii=False, indent=2) + '\n',
                                encoding='utf-8')
                report['saved'] = str(path.relative_to(ROOT))
            print(json.dumps(report, ensure_ascii=False, indent=2))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        main()
    except pymysql.MySQLError as exc:
        print(f'DB 오류 번호: {exc.args[0]}', file=sys.stderr)
        sys.exit(1)
