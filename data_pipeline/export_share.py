"""팀원에게 넘길 DB 덤프 파일(share/support_rag_share_<날짜>.sql.gz)을 만듭니다.

실행: python export_share.py         # 공유 범위(in_scope=1) 공고 100건만 (기본)
      python export_share.py --all   # DB 전체(공고 1,000건 등)

[덤프(dump)가 뭔가요?]
  DB의 표 구조와 내용을 "그대로 다시 만들 수 있는 SQL 명령 모음" 파일로 적어 낸 것입니다.
  팀원은 이 파일을 자기 MariaDB에 실행하기만 하면 똑같은 표와 데이터를 갖게 됩니다.
  (이사할 때 짐을 상자에 번호 붙여 싸는 것과 비슷합니다. 받는 쪽은 순서대로 풀기만 하면 됩니다.)

[담는 범위] 기본은 set_scope.py로 표시한 공유 범위 공고(in_scope=1)와 그 공고에 딸린 지역·문서·조각·벡터만 담습니다.

[담는 표] 공고 검색·답변에 필요한 5개
  announcements        공고(원래 값 + 정규화 값, 마감 표시 is_active)
  announcement_regions 공고-지역(1:N)
  documents            첨부 문서 목록과 Markdown 본문
  document_chunks      검색용 조각
  chunk_embeddings     조각 벡터(KURE-v1, 1024)

[빼는 값] 팀원에게 쓸모가 없거나 공유하지 않는 편이 나은 값은 칸은 남기고 값만 비웁니다(NULL).
  documents.local_path   : 이 컴퓨터의 파일 경로(사용자 폴더 이름 포함)
  documents.download_url : 일회성 다운로드 토큰이 붙은 주소(시간이 지나면 만료)
  칸 자체는 남겨서 표 구조가 원본과 같게 합니다. 그래야 같은 코드가 팀원 DB에서도 그대로 돌아갑니다.

[일반 mariadb-dump를 쓰지 않는 이유]
  mariadb-dump는 특정 칸의 값만 비워서 내보낼 수 없습니다. 그래서 표 구조(SHOW CREATE TABLE)와
  내용(SELECT)을 직접 읽어 SQL로 적습니다. 벡터 칸은 글 모양('[0.1,...]')으로 꺼내 VEC_FromText()로 다시 넣습니다.

[복원(팀원 쪽)] MariaDB 11.7 이상(VECTOR 기능)이 필요합니다. 자세한 방법은 docs/데이터_사양서.md 참고.
  gunzip -c support_rag_share_<날짜>.sql.gz | mariadb -u<사용자> -p <DB이름>
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from embedding import DIMENSION, MODEL_NAME

# 순서가 중요합니다: 다른 표가 참조하는 표(공고)를 먼저 만들어야 합니다.
TABLES = ['announcements', 'announcement_regions', 'documents', 'document_chunks', 'chunk_embeddings']
# 값을 비울 칸 {표: [칸, ...]}
BLANK = {'documents': ['local_path', 'download_url']}

# 공유 범위(in_scope=1, set_scope.py로 표시한 공고 100건)만 담기 위한 표별 조건입니다. --all이면 조건 없이 전체.
SCOPE = 'SELECT announcement_id FROM announcements WHERE in_scope = 1'
SCOPE_WHERE = {
    'announcements': 'in_scope = 1',
    'announcement_regions': f'announcement_id IN ({SCOPE})',
    'documents': f'announcement_id IN ({SCOPE})',
    'document_chunks': f'announcement_id IN ({SCOPE})',
    'chunk_embeddings': f'chunk_id IN (SELECT chunk_id FROM document_chunks WHERE announcement_id IN ({SCOPE}))',
}
VECTOR_COLUMNS = {'chunk_embeddings': ['embedding']}
BATCH = 100   # INSERT 한 문장에 담을 행 수


def main():
    import pymysql
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description='팀 공유 덤프 만들기')
    parser.add_argument('--all', action='store_true', help='공유 범위가 아니라 DB 전체를 내보내기')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    load_dotenv(root / '.env')
    conn = pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=os.getenv('DB_PASSWORD'),
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=False, connect_timeout=10)
    now = datetime.now(ZoneInfo('Asia/Seoul'))
    out_dir = root / 'share'
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f'support_rag_share_{now:%Y%m%d}.sql.gz'
    counts = {}
    try:
        with conn.cursor() as cur, gzip.open(out, 'wt', encoding='utf-8') as f:
            # 모든 표를 같은 시점의 모습으로 읽기 위해 "읽기 전용 스냅숏" 트랜잭션을 엽니다.
            cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')

            f.write(f'-- 지원사업 공고 RAG 공유 덤프 ({now:%Y-%m-%d %H:%M} KST)\n')
            f.write(f'-- 표: {", ".join(TABLES)} / 임베딩 모델: {MODEL_NAME} ({DIMENSION}차원, 코사인)\n')
            f.write('-- MariaDB 11.7 이상 필요. 같은 이름의 표가 있으면 지우고 다시 만듭니다.\n')
            f.write('SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS = 0;\nSET UNIQUE_CHECKS = 0;\n\n')
            # 다시 만들기 전에 기존 표를 지웁니다(참조하는 표부터 거꾸로).
            for table in reversed(TABLES):
                f.write(f'DROP TABLE IF EXISTS `{table}`;\n')
            f.write('\n')

            for table in TABLES:
                # 1) 표 구조
                cur.execute(f'SHOW CREATE TABLE `{table}`')
                f.write(cur.fetchone()[1] + ';\n\n')

                # 2) 칸 목록을 읽고, 비울 칸과 벡터 칸은 읽는 방법을 바꿉니다.
                cur.execute(f'SHOW COLUMNS FROM `{table}`')
                columns = [r[0] for r in cur.fetchall()]
                select = []
                for c in columns:
                    if c in BLANK.get(table, []):
                        select.append(f'NULL AS `{c}`')
                    elif c in VECTOR_COLUMNS.get(table, []):
                        select.append(f'VEC_ToText(`{c}`) AS `{c}`')
                    else:
                        select.append(f'`{c}`')
                where = '' if args.all else f' WHERE {SCOPE_WHERE[table]}'
                cur.execute(f"SELECT {', '.join(select)} FROM `{table}`{where}")

                # 3) 내용: 100행씩 INSERT 문으로 적습니다. 값은 pymysql의 escape로 안전하게 감쌉니다.
                n = 0
                head = f"INSERT INTO `{table}` ({', '.join('`' + c + '`' for c in columns)}) VALUES\n"
                while True:
                    rows = cur.fetchmany(BATCH)
                    if not rows:
                        break
                    values = []
                    for row in rows:
                        cells = []
                        for c, v in zip(columns, row):
                            if c in VECTOR_COLUMNS.get(table, []) and v is not None:
                                cells.append(f'VEC_FromText({conn.escape(v)})')
                            else:
                                cells.append(conn.escape(v))
                        values.append('(' + ','.join(cells) + ')')
                    f.write(head + ',\n'.join(values) + ';\n')
                    n += len(rows)
                f.write('\n')
                counts[table] = n
            f.write('SET UNIQUE_CHECKS = 1;\nSET FOREIGN_KEY_CHECKS = 1;\n')
            conn.commit()
    finally:
        conn.close()

    # 받은 파일이 깨지지 않았는지 팀원이 확인할 수 있게 지문(SHA-256)과 행 수를 함께 적어 둡니다.
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    manifest = {
        'file': out.name, 'created_at': now.isoformat(timespec='seconds'),
        'size_mb': round(out.stat().st_size / 1024 / 1024, 1), 'sha256': digest,
        'rows': counts, 'embedding_model': MODEL_NAME, 'embedding_dim': DIMENSION, 'distance': 'cosine',
        'scope': 'DB 전체' if args.all else '공유 범위 공고(in_scope=1)만',
        'blanked_columns': BLANK, 'mariadb_min_version': '11.7',
    }
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except ImportError as exc:
        print(f'패키지가 없습니다: {exc}. 가상환경(.venv)을 켰는지 확인하세요.', file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f'{type(exc).__name__}: {getattr(exc, "args", [""])[0]}', file=sys.stderr)
        sys.exit(1)
