"""수집한 실제 CSV를 MariaDB 공고·문서 테이블에 저장합니다.

실행: python load_bizinfo.py --run-dir data/runs/실행폴더명
같은 파일을 재실행하면 공고·문서 ID 기준으로 갱신합니다. 기존 행을 삭제하지 않습니다.
첨부파일 본문은 아직 NULL이며, 다운로드·Markdown 변환 단계에서 채웁니다.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

# 이 순서가 SQL INSERT 컬럼 순서입니다. CSV의 헤더 이름으로 값을 읽습니다.
ANNOUNCEMENT_FIELDS = [
    'announcement_id', 'title', 'organization', 'executing_agency', 'category',
    'subcategory', 'target', 'application_period_raw', 'summary_html',
    'application_method', 'contact', 'source_url', 'hashtags',
    'source_created_at', 'source_updated_at', 'collected_at',
]
DOCUMENT_FIELDS = ['document_id', 'announcement_id', 'role', 'filename',
                   'format', 'download_url', 'status']


def read_csv(path, fields):
    """CSV 헤더를 확인하고 행 목록을 반환합니다."""
    # UTF-8 BOM을 처리하고 따옴표 안의 줄바꿈도 본문으로 읽습니다.
    with path.open(encoding='utf-8-sig', newline='') as file:
        reader = csv.DictReader(file)
        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError(f'{path.name}: 필요한 컬럼이 없습니다.')
        rows = list(reader)
    if not rows:
        raise ValueError(f'{path.name}: 데이터가 비어 있습니다.')
    if any(any(row.get(k) is None for k in fields) for row in rows):
        raise ValueError(f'{path.name}: CSV 행의 컬럼이 부족합니다.')
    return rows


def validate(announcements, documents):
    """DB에 넣기 전에 ID 중복, 공고 연결, 필수값을 확인합니다."""
    aids = {row['announcement_id'] for row in announcements}
    dids = {row['document_id'] for row in documents}
    if len(aids) != len(announcements) or len(dids) != len(documents):
        raise ValueError('CSV 안에 중복 ID가 있습니다.')
    if any(not row['announcement_id'] or not row['title'] for row in announcements):
        raise ValueError('공고 ID 또는 제목이 비어 있습니다.')
    if any(row['announcement_id'] not in aids for row in documents):
        raise ValueError('문서가 참조하는 공고가 이번 공고 목록에 없습니다.')
    if any(len(row['document_id']) != 64 for row in documents):
        raise ValueError('문서 ID 길이가 올바르지 않습니다.')


def upsert(cursor, table, fields, rows, run_name, preserve=()):
    """없으면 추가하고, 같은 ID가 있으면 지정한 컬럼만 갱신합니다."""
    columns = fields + ['source_run']
    placeholders = ', '.join(['%s'] * len(columns))
    # SQL의 테이블·컬럼 이름은 위 코드의 고정 목록만 사용합니다.
    # CSV 내용은 SQL 문자열에 직접 붙이지 않고 %s 매개변수로 전달합니다.
    updates = ', '.join(f'`{c}`=VALUES(`{c}`)' for c in columns[1:] if c not in preserve)
    sql = f"INSERT INTO `{table}` ({', '.join('`'+c+'`' for c in columns)}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {updates}"
    values = [tuple(row[k] for k in fields) + (run_name,) for row in rows]
    # 여러 행을 묶어서 보내 DB 통신 횟수를 줄입니다.
    for start in range(0, len(values), 200):
        cursor.executemany(sql, values[start:start + 200])


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True,
                        help='수집 결과 폴더: 어느 수집본을 넣는지 명시적으로 선택')
    args = parser.parse_args()
    run = args.run_dir.resolve()
    announcements = read_csv(run / 'announcements.csv', ANNOUNCEMENT_FIELDS)
    documents = read_csv(run / 'documents.csv', DOCUMENT_FIELDS)
    validate(announcements, documents)

    # 프로젝트 .env에 있는 비밀번호를 사용합니다. 비밀번호를 출력하지 않습니다.
    load_dotenv(root / '.env')
    password = os.getenv('DB_PASSWORD')
    if not password:
        raise ValueError('DB_PASSWORD 설정이 없습니다.')
    connection = pymysql.connect(
        host=os.getenv('DB_HOST', '127.0.0.1'),
        port=int(os.getenv('DB_PORT', '3380')),
        user=os.getenv('DB_USER', 'manager'),
        password=password,
        database=os.getenv('DB_NAME', 'support_rag'),
        charset='utf8mb4', autocommit=False, connect_timeout=10,
    )
    try:
        with connection.cursor() as cursor:
            # CREATE TABLE은 MariaDB에서 자동 커밋됩니다. 테이블 생성과 데이터 저장을 구분합니다.
            # 기존 테이블은 삭제하지 않으며, 구조가 다르면 오류를 내고 데이터 저장을 중단합니다.
            schema = (root / 'schema.sql').read_text(encoding='utf-8')
            schema = '\n'.join(line for line in schema.splitlines() if not line.lstrip().startswith('--'))
            for statement in schema.split(';'):
                if statement.strip():
                    cursor.execute(statement)

            connection.begin()
            # 공고를 먼저 저장해야 문서의 외래키가 참조할 공고가 존재합니다.
            upsert(cursor, 'announcements', ANNOUNCEMENT_FIELDS, announcements, run.name)
            # 이미 다운로드·파싱한 문서의 상태를 pending_download로 되돌리지 않습니다.
            # 본문·파일경로·오류·파싱시각 컬럼은 이 적재 코드에서 수정하지 않습니다.
            upsert(cursor, 'documents', DOCUMENT_FIELDS, documents, run.name,
                   preserve=('status', 'announcement_id'))

            # 이번 수집본이 모두 저장됐는지 커밋 전에 확인합니다.
            counts = {}
            for table, expected in [('announcements', len(announcements)), ('documents', len(documents))]:
                cursor.execute(f'SELECT COUNT(*) FROM `{table}` WHERE source_run=%s', (run.name,))
                counts[table] = cursor.fetchone()[0]
                if counts[table] != expected:
                    raise ValueError(f'{table}: 입력 건수와 저장 건수가 다릅니다.')
            cursor.execute('SELECT COUNT(*) FROM documents d LEFT JOIN announcements a ON a.announcement_id=d.announcement_id WHERE a.announcement_id IS NULL')
            if cursor.fetchone()[0]:
                raise ValueError('공고와 연결되지 않은 문서가 있습니다.')
        connection.commit()  # 두 테이블이 모두 정상일 때만 데이터 변경 확정
    except Exception:
        connection.rollback()  # 데이터 적재가 실패하면 이번 데이터 변경 취소
        raise
    finally:
        connection.close()

    report = {'source_run': run.name, 'stored_rows_in_run': counts,
              'note': 'API 정보와 문서 목록 적재 완료. 첨부 다운로드 및 Markdown 변환은 아직 수행하지 않았습니다.'}
    (run / 'db_load_summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except pymysql.MySQLError as exc:
        # DB 오류 내용에 본문이나 접속 정보가 섞일 수 있어 오류 번호만 출력합니다.
        print(f'DB 오류 번호: {exc.args[0]}. 적재를 중단했습니다.', file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
