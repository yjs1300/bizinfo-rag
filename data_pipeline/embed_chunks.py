"""조각(document_chunks)의 embed_text를 KURE-v1 벡터로 바꿔 chunk_embeddings 표에 저장합니다.

실행: python embed_chunks.py --dry-run   (모델을 불러오지 않고, 몇 개를 임베딩해야 하는지만 출력)
      python embed_chunks.py             (실제로 임베딩하고 저장)
      python embed_chunks.py --limit 50  (시험용: 50개만)

[하는 일]
  1. "아직 벡터가 없는 조각"과 "글이 바뀐 조각(지문이 달라진 것)"만 고릅니다(증분 갱신).
     이미 임베딩했고 그대로인 조각은 건너뜁니다. 그래서 두 번째 실행은 금방 끝납니다.
  2. 고른 조각을 64개씩 묶어 모델에 넣고 벡터를 만듭니다(Mac GPU 사용).
  3. 묶음마다 바로 DB에 저장(commit)합니다.
     중간에 멈춰도 저장된 것은 남고, 다시 실행하면 남은 것만 이어서 합니다.
     (정규화·청킹은 "전부 아니면 전부 취소"였지만, 임베딩은 오래 걸려 이어 하기가 더 중요합니다.
      벡터 한 행은 그 자체로 완결된 결과라, 일부만 저장돼도 틀린 데이터가 되지 않습니다.)
  4. 끝나면 개수·걸린 시간·조각 1개당 시간을 출력하고 data/embed_runs/에 기록합니다.

순서: chunk_documents.py(청킹) 다음에 실행합니다.
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from embedding import DIMENSION, MODEL_NAME, to_vector_text

BATCH = 64   # 한 번에 모델에 넣고 저장하는 조각 수


def main():
    import os
    import pymysql
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='모델을 불러오지 않고 대상 개수만 출력')
    parser.add_argument('--limit', type=int, help='시험용: 이 개수만 임베딩')
    args = parser.parse_args()

    # .env 파일에서 DB 비밀번호를 읽습니다(화면에는 절대 출력하지 않음).
    load_dotenv(root / '.env')
    password = os.getenv('DB_PASSWORD')
    if not password:
        raise ValueError('DB_PASSWORD 설정이 없습니다.')
    conn = pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=password,
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=False, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)
    report = {'model': MODEL_NAME}
    try:
        with conn.cursor() as cur:
            # 다른 프로그램이 표를 붙잡고 있으면 30초 뒤 오류로 알려 줍니다(무한정 기다리지 않음).
            cur.execute('SET SESSION lock_wait_timeout = 30')
            cur.execute('SET SESSION innodb_lock_wait_timeout = 30')

            if not args.dry_run:
                # 표 만들기(이미 있으면 건너뜀). '--'로 시작하는 설명 줄은 빼고 실행합니다.
                ddl = (root / 'schema_v4_embeddings.sql').read_text(encoding='utf-8')
                ddl = '\n'.join(l for l in ddl.splitlines() if not l.lstrip().startswith('--'))
                for statement in ddl.split(';'):
                    if statement.strip():
                        cur.execute(statement)
                conn.commit()

            # 임베딩할 조각 고르기
            #   e.chunk_id IS NULL           : 아직 벡터가 없음(새 조각)
            #   embedded_hash <> content_hash : 조각 글이 바뀜(다시 해야 함)
            #   model <> 지금 모델            : 모델을 바꿨음(다시 해야 함)
            # dry-run 때는 표가 아직 없을 수 있어 먼저 있는지 확인합니다.
            cur.execute("SELECT COUNT(*) AS n FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'chunk_embeddings'")
            table_exists = cur.fetchone()['n'] > 0
            if table_exists:
                cur.execute('SELECT c.chunk_id, c.embed_text, c.content_hash FROM document_chunks c '
                            'LEFT JOIN chunk_embeddings e ON e.chunk_id = c.chunk_id '
                            'WHERE e.chunk_id IS NULL OR e.embedded_hash <> c.content_hash OR e.model <> %s',
                            (MODEL_NAME,))
            else:
                cur.execute('SELECT chunk_id, embed_text, content_hash FROM document_chunks')
            todo = cur.fetchall()
            cur.execute('SELECT COUNT(*) AS n FROM document_chunks')
            total = cur.fetchone()['n']
            conn.commit()   # 읽기 트랜잭션을 바로 닫아 다른 프로그램을 막지 않게 합니다.
            if args.limit:
                todo = todo[:args.limit]
            report.update({'chunks_total': total, 'to_embed': len(todo), 'already_done': total - len(todo)})

            if args.dry_run or not todo:
                report['mode'] = 'dry-run (DB 변경 없음)' if args.dry_run else '할 일 없음(모두 최신)'
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return

            # 비슷한 길이끼리 묶으면 GPU가 빈칸 채우기(padding)를 덜 해서 빨라집니다.
            todo.sort(key=lambda r: len(r['embed_text']))

            from embedding import device, embed_texts, get_model
            started = time.time()
            print(f'모델 불러오는 중: {MODEL_NAME} (처음이면 약 2.3GB 다운로드)', file=sys.stderr)
            get_model()
            report['device'] = device()
            load_seconds = time.time() - started

            sql = ('INSERT INTO chunk_embeddings (chunk_id, embedding, model, embedded_hash) '
                   'VALUES (%s, VEC_FromText(%s), %s, %s) '
                   'ON DUPLICATE KEY UPDATE embedding = VALUES(embedding), model = VALUES(model), '
                   'embedded_hash = VALUES(embedded_hash)')
            done = 0
            encode_started = time.time()
            for i in range(0, len(todo), BATCH):
                batch = todo[i:i + BATCH]
                vectors = embed_texts([r['embed_text'] for r in batch], batch_size=16)
                if vectors.shape[1] != DIMENSION:
                    raise ValueError(f'벡터 크기가 {vectors.shape[1]}입니다. {DIMENSION}이어야 합니다.')
                cur.executemany(sql, [(r['chunk_id'], to_vector_text(v), MODEL_NAME, r['content_hash'])
                                      for r, v in zip(batch, vectors)])
                conn.commit()   # 묶음마다 저장: 중간에 멈춰도 여기까지는 남습니다.
                done += len(batch)
                print(f'  {done:,}/{len(todo):,} 저장 ({time.time() - encode_started:.0f}초)', file=sys.stderr)
            seconds = time.time() - encode_started

            # 마지막 확인: 모든 조각에 최신 벡터가 있는지
            cur.execute('SELECT COUNT(*) AS n FROM document_chunks c '
                        'LEFT JOIN chunk_embeddings e ON e.chunk_id = c.chunk_id '
                        'WHERE e.chunk_id IS NULL OR e.embedded_hash <> c.content_hash OR e.model <> %s',
                        (MODEL_NAME,))
            remaining = cur.fetchone()['n']
            conn.commit()
            report.update({
                'embedded_now': done,
                'remaining': remaining,
                'model_load_seconds': round(load_seconds, 1),
                'embed_seconds': round(seconds, 1),
                'ms_per_chunk': round(seconds * 1000 / done, 1) if done else None,
                'mode': 'DB 반영 완료' if not args.limit else f'시험 실행(--limit {args.limit})',
            })
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # 실행 기록을 data/embed_runs/<시각>/summary.json에 남깁니다(보고서의 비용·시간 근거).
    out = root / 'data' / 'embed_runs' / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report['saved_to'] = str(out)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except ImportError as exc:
        print(f'패키지가 없습니다: {exc}. 가상환경(.venv)을 켰는지, sentence-transformers를 설치했는지 확인하세요.',
              file=sys.stderr)
        sys.exit(1)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        code = getattr(exc, 'args', [''])[0]
        if code == 1205:
            print('다른 프로그램(DB 도구 등)이 표를 붙잡고 있어 30초 기다리다 멈췄습니다. '
                  'DB 도구에서 Commit/Rollback 하거나 연결을 닫은 뒤 다시 실행하세요.', file=sys.stderr)
        else:
            # DB 오류 메시지에 본문이 섞일 수 있어 종류와 번호만 출력합니다.
            print(f'{type(exc).__name__}: {code}', file=sys.stderr)
        sys.exit(1)
