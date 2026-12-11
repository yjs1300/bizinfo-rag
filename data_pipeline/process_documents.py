"""공고문·첨부파일을 최대 100개 처리하고 반드시 종료하는 로컬 Markdown 변환기.

실행: python process_documents.py --limit 100
재시도: python process_documents.py --limit 100 --retry-failed
공유 범위 공고의 첨부 전체: python process_documents.py --scope --limit 100
  (in_scope=1 공고의 대표 공고문 + 추가 첨부. PDF·HWPX·엑셀·워드·파워포인트와,
   ZIP은 풀어서 안의 같은 형식 파일들을 한 문서로 이어 붙입니다. HWP·그림 파일은 변환하지 않습니다.)

DB에서 처리 대상 선택 → 원본 다운로드 → 로컬 파싱 → Markdown 및 DB 저장.
한 파일이 실패해도 다음 파일로 진행합니다. 완료한 문서는 자동으로 건너뜁니다.
LLM·임베딩 API를 사용하지 않으며, 외부 통신은 기업마당과 필요한 모델 다운로드입니다.
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import multiprocessing as mp
import os
import re
import resource
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pymysql
import requests
from dotenv import load_dotenv

from collect_bizinfo import ENDPOINT, document_rows, records


def timestamp():
    return datetime.now(ZoneInfo('Asia/Seoul')).isoformat()


def memory_mb():
    # macOS의 ru_maxrss는 바이트, Linux는 KiB입니다. 파서 프로세스의 최고 메모리입니다.
    amount = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return amount / (1024 * 1024 if sys.platform == 'darwin' else 1024)


# --scope 때 변환하는 형식. HWP(옛 한글)는 변환 도구가 없어 제외, 그림(jpg·png)은 글자 인식(OCR)이 부정확해 제외합니다.
SCOPE_FORMATS = ('pdf', 'hwpx', 'xlsx', 'docx', 'pptx', 'zip')
# ZIP 안에서 꺼내 변환할 형식(ZIP 안의 ZIP은 풀지 않습니다).
ZIP_INNER_FORMATS = ('pdf', 'hwpx', 'xlsx', 'docx', 'pptx')
ZIP_EXPANDED_LIMIT = 300 * 1024 * 1024   # 압축을 풀었을 때 전체 크기 상한(압축 폭탄 방지)
# ZIP 안 파일 수 상한. 처음 30으로 했다가, 과제제안요구서(RFP) 78개(대부분 HWPX, 풀어도 6.8MB)를 묶은 정상 ZIP이
# 막혀서 200으로 올렸습니다(2026-12-11). 크기 상한(300MB)은 그대로 두어 압축 폭탄은 계속 막습니다.
ZIP_MAX_FILES = 200

# 긴 PDF 처리 규칙(2026-12-11 추가, docs/조치기록.md 참고)
#   190쪽 시행지침 PDF가 제한 시간 120초를 넘겨 실패했습니다. 원인은 이미 글자 정보(텍스트 층)가 있는 PDF인데도
#   쪽마다 그림에서 글자를 읽는 OCR을 돌렸기 때문입니다.
#   -> 쪽수가 LONG_PDF_PAGES보다 많고 글자 층이 충분하면 OCR을 끄고, 제한 시간은 쪽수에 맞춰 늘립니다.
LONG_PDF_PAGES = 30
TEXT_LAYER_RATIO = 0.7          # 글자가 100자 이상 뽑히는 쪽이 70% 이상이면 "글자 층 충분"
PDF_TIMEOUT_MAX = 900           # 아무리 길어도 15분 넘게는 기다리지 않음


def pdf_profile(source):
    """PDF 쪽수와 '글자 층이 있는 쪽'의 비율을 빠르게 잽니다(내용은 저장하지 않음)."""
    from pypdf import PdfReader
    reader = PdfReader(source)
    pages = len(reader.pages)
    with_text = 0
    for page in reader.pages:
        try:
            if len((page.extract_text() or '').strip()) >= 100:
                with_text += 1
        except Exception:
            pass
    return pages, (with_text / pages if pages else 0.0)


def pdf_settings(source):
    """이 PDF에 쓸 (OCR 사용 여부, 제한 시간 초)를 정합니다.

    예) 10쪽 공고문        -> OCR 사용, 120초 (예전과 같음)
        190쪽, 글자층 91%  -> OCR 끔,   380초 (쪽당 2초)
    """
    try:
        pages, ratio = pdf_profile(source)
    except Exception:
        return True, 120
    if pages <= LONG_PDF_PAGES:
        return True, 120
    return ratio < TEXT_LAYER_RATIO, min(PDF_TIMEOUT_MAX, max(120, pages * 2))


def zip_member_name(info):
    """ZIP 안 파일 이름을 읽습니다.

    한국 Windows에서 만든 ZIP은 이름을 CP949(옛 한글 코드)로 적고 'UTF-8' 표시를 하지 않는 경우가 많습니다.
    파이썬은 그 이름을 CP437로 읽어 글자가 깨지므로, UTF-8 표시가 없으면 CP949로 다시 읽어 봅니다.
    """
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode('cp437').decode('cp949')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def convert_to_markdown(source, fmt, state):
    """파일 하나를 Markdown 글로 바꿉니다. state는 무거운 변환기(docling)를 한 번만 만들어 재사용하는 보관함입니다."""
    if fmt == 'hwpx':
        from hwpx_tomd import to_markdown
        # 병합 문맥은 각 행에 반복하되, 숫자 합계에 그대로 사용하면 안 됩니다.
        return to_markdown(source, merge_fill=True, cell_br=True)
    if fmt == 'zip':
        return convert_zip(source, state)
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.base_models import InputFormat, ConversionStatus
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    do_ocr, timeout = pdf_settings(source) if fmt == 'pdf' else (True, 120)
    key = (do_ocr, timeout)
    converters = state.setdefault('converters', {})
    if key not in converters:
        options = PdfPipelineOptions(document_timeout=timeout)
        options.do_ocr = do_ocr
        # 표 분석은 유지하고, 외부 모델 서비스 호출은 비활성화합니다.
        options.enable_remote_services = False
        # PDF 설정만 따로 주고, 엑셀·워드·파워포인트는 docling 기본 설정을 씁니다.
        converters[key] = DocumentConverter(
            allowed_formats=[InputFormat.PDF, InputFormat.XLSX, InputFormat.DOCX, InputFormat.PPTX],
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    state['pdf_settings'] = {'ocr': do_ocr, 'timeout': timeout} if fmt == 'pdf' else None
    result = converters[key].convert(source)
    if result.status != ConversionStatus.SUCCESS:
        # 제한 시간 초과 등으로 일부만 변환된 경우. 반쪽 문서를 저장하지 않습니다.
        raise ValueError('pdf_incomplete_or_timeout' if fmt == 'pdf' else 'incomplete_conversion')
    return result.document.export_to_markdown(page_break_placeholder='<!-- page-break -->')


def convert_zip(source, state):
    """ZIP을 풀어 안의 변환 가능한 파일을 하나씩 바꾸고, 파일마다 '# 파일명' 제목을 붙여 이어 붙입니다.

    예) 신청서류.zip 안에 '1. 신청서.hwpx', '2. 사업계획서.hwpx'가 있으면
        # 1. 신청서
        (신청서 내용)
        # 2. 사업계획서
        (사업계획서 내용)
    파일 이름의 폴더 경로는 쓰지 않고 임시 폴더에 번호 이름으로 꺼내므로, ZIP 안 경로로 엉뚱한 곳에 쓰이는 일이 없습니다.
    """
    import tempfile
    parts, skipped = [], []
    with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory() as tmp:
        members = [i for i in archive.infolist() if not i.is_dir()]
        if sum(i.file_size for i in members) > ZIP_EXPANDED_LIMIT or len(members) > ZIP_MAX_FILES:
            raise ValueError('zip_size_or_count_limit')
        for n, info in enumerate(sorted(members, key=zip_member_name)):
            name = Path(zip_member_name(info)).name
            ext = Path(name).suffix.lower().lstrip('.')
            if ext not in ZIP_INNER_FORMATS:
                skipped.append(ext or 'none')
                continue
            inner = Path(tmp) / f'{n}.{ext}'
            inner.write_bytes(archive.read(info))
            try:
                validate_file(inner, ext)
                text = convert_to_markdown(str(inner), ext, state)
            except Exception:
                skipped.append(ext)
                continue
            if text.strip():
                parts.append(f'# {Path(name).stem}\n\n{text.strip()}')
    state['zip_skipped'] = skipped
    if not parts:
        # 예) 안에 HWP 파일만 7개 든 ZIP: 실패가 아니라 "변환할 수 있는 파일이 없음"으로 구분해 기록합니다.
        raise ValueError('zip_no_convertible_files:' + ','.join(sorted(set(skipped))))
    return '\n\n'.join(parts)


def parser_worker(pipe, log_path):
    """파서를 별도 프로세스에서 재사용합니다. 시간 초과 시 이 프로세스만 종료합니다."""
    with open(log_path, 'a', encoding='utf-8', buffering=1) as log:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            state = {}   # 변환기 보관함(처음 한 번 만들고 계속 재사용)
            while True:
                try:
                    task = pipe.recv()
                except EOFError:
                    return
                if task is None:
                    return
                source, fmt, destination = task
                start = time.perf_counter()
                usage = resource.getrusage(resource.RUSAGE_SELF)
                cpu_before = usage.ru_utime + usage.ru_stime
                state.pop('zip_skipped', None); state.pop('pdf_settings', None)
                try:
                    markdown = convert_to_markdown(source, fmt, state)
                    if not markdown.strip():
                        raise ValueError('empty_markdown')
                    # 중간에 종료되어도 반쪽 파일이 남지 않도록 임시 파일 저장 후 교체합니다.
                    out = Path(destination)
                    temp = out.with_suffix('.md.part')
                    temp.write_text(markdown, encoding='utf-8')
                    temp.replace(out)
                    flags = []
                    if re.search(r'([^\W_]+)(?:\s+\1){2,}', markdown):
                        flags.append('repeated_text_candidate')
                    answer = {'ok': True, 'chars': len(markdown), 'quality_flags': flags}
                    if state.get('pdf_settings'):
                        answer['pdf_settings'] = state['pdf_settings']
                    if state.get('zip_skipped'):
                        # ZIP 안에서 변환하지 못한 파일의 형식 목록(예: ['hwp','jpg'])
                        answer['zip_skipped'] = state['zip_skipped']
                except Exception as exc:
                    # 파일 내용이나 URL이 오류 메시지로 유출되지 않도록, 우리가 직접 정한 짧은 오류 코드
                    # (예: pdf_incomplete_or_timeout, zip_no_convertible_files:hwp)만 그대로 남기고
                    # 그 밖의 오류는 종류 이름(예: RuntimeError)만 전달합니다.
                    message = str(exc)
                    if isinstance(exc, ValueError) and re.fullmatch(r'[a-z0-9_]+(:[a-z0-9_,]+)?', message):
                        answer = {'ok': False, 'error': message}
                    else:
                        answer = {'ok': False, 'error': type(exc).__name__}
                usage = resource.getrusage(resource.RUSAGE_SELF)
                answer.update(parse_seconds=round(time.perf_counter()-start, 2),
                              cpu_seconds=round(usage.ru_utime+usage.ru_stime-cpu_before, 2),
                              peak_worker_memory_mb=round(memory_mb(), 1))
                pipe.send(answer)


def connect():
    return pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'),
                           port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=os.environ['DB_PASSWORD'],
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=True, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)


def validate_file(path, fmt):
    """받은 파일이 정말 그 형식인지 확인합니다(오류 안내 페이지를 파일로 받는 경우 등을 거름)."""
    if fmt == 'pdf':
        with path.open('rb') as f:
            if not f.read(1024).lstrip().startswith(b'%PDF-'):
                raise ValueError('not_pdf')
    elif fmt in ('xlsx', 'docx', 'pptx'):
        # 엑셀·워드·파워포인트도 속은 ZIP이고, 안에 [Content_Types].xml이 있습니다.
        with zipfile.ZipFile(path) as archive:
            if '[Content_Types].xml' not in archive.namelist():
                raise ValueError(f'not_{fmt}')
    elif fmt == 'zip':
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError('broken_zip')
    else:
        # HWPX는 ZIP 안에 Contents/section*.xml을 가진 문서 형식입니다.
        with zipfile.ZipFile(path) as archive:
            if not any(n.startswith('Contents/section') and n.endswith('.xml') for n in archive.namelist()):
                raise ValueError('not_hwpx')
            if sum(n.file_size for n in archive.infolist()) > 300 * 1024 * 1024:
                raise ValueError('hwpx_expanded_size_limit')


DOWNLOAD_TRIES = 3          # 연결이 끊기면 최대 3번까지 시도
DOWNLOAD_PAUSE = 0.5        # 파일 사이 쉬는 시간(초): 서버에 연달아 요청을 몰아 보내지 않기 위해


def fetch_file(session, url, path, fmt):
    """일시적인 연결 끊김(ConnectionError·Timeout)이면 2초, 4초 쉬고 다시 받습니다.

    2026-12-11: 첨부 137개를 연달아 받다가 2개가 ConnectionError로 실패해 추가했습니다.
    HTTP 404처럼 다시 받아도 소용없는 오류는 바로 실패로 처리합니다.
    """
    for attempt in range(1, DOWNLOAD_TRIES + 1):
        try:
            return fetch_file_once(session, url, path, fmt)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == DOWNLOAD_TRIES:
                raise
            time.sleep(2 ** attempt)


def fetch_file_once(session, url, path, fmt):
    """파일명 대신 문서 ID로 저장해 동일 이름 충돌을 막습니다."""
    temp = path.with_suffix(path.suffix + '.part')
    size = 0
    try:
        with session.get(url, stream=True, timeout=(10, 45)) as response:
            if response.status_code != 200:
                raise ValueError(f'http_{response.status_code}')
            with temp.open('wb') as out:
                for block in response.iter_content(256 * 1024):
                    size += len(block)
                    if size > 50 * 1024 * 1024:
                        raise ValueError('file_over_50mb')
                    out.write(block)
        validate_file(temp, fmt)
        temp.replace(path)
        return size
    finally:
        temp.unlink(missing_ok=True)


def refreshed_urls(session):
    """저장된 다운로드 토큰이 만료될 수 있어 API에서 현재 URL을 한 번 읽습니다."""
    key = os.getenv('BIZINFO_API_KEY')
    if not key:
        return {}
    try:
        response = session.get(ENDPOINT, params={'crtfcKey':key, 'dataType':'json','searchCnt':1000}, timeout=(10,60))
        if response.status_code != 200:
            return {}
        result = {}
        for item in records(response.json()):
            aid = str(item.get('pblancId') or item.get('seq') or '')
            for row in document_rows(item, aid):
                result[row['document_id']] = row['download_url']
        return result
    except (requests.RequestException, ValueError):
        return {}


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--retry-failed', action='store_true')
    # update_all.py(갱신 버튼)가 "이번에 받아 온 공고들의 대표 공고문만" 변환할 때 씁니다.
    # 예) --announcements PBLN_000000000128340 PBLN_000000000128339
    parser.add_argument('--announcements', nargs='*', help='이 공고 ID들의 대표 공고문만 처리')
    # 공유 범위(in_scope=1, set_scope.py로 표시) 공고의 대표 공고문 + 추가 첨부를 모두 처리합니다.
    parser.add_argument('--scope', action='store_true', help='공유 범위 공고의 첨부 전체 처리')
    args = parser.parse_args()
    if args.announcements is not None and not args.announcements:
        print('대상 공고가 없어 변환할 문서가 없습니다.', flush=True)
        return
    if not 1 <= args.limit <= 100:
        parser.error('이번 운영 규칙은 1회 최대 100개입니다.')
    load_dotenv(root / '.env')
    batches = root / 'data' / 'processing_runs'
    batches.mkdir(parents=True, exist_ok=True)
    # 실수로 동시에 실행해 같은 문서를 중복 처리하지 않도록 잠금을 잡습니다.
    lock = (batches / 'process.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise ValueError('이미 문서 처리 프로그램이 실행 중입니다.')
    batch = batches / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M%S')
    batch.mkdir(exist_ok=False)
    originals = root / 'data' / 'documents'
    markdowns = root / 'data' / 'markdown_documents'
    originals.mkdir(exist_ok=True); markdowns.mkdir(exist_ok=True)
    conn = connect()
    states = ['pending_download', 'downloaded']
    if args.retry_failed:
        states += ['download_failed', 'parse_failed']
    # --announcements가 있으면 그 공고들의 문서만 고르도록 조건을 덧붙입니다.
    only = ''
    only_params = ()
    if args.announcements:
        only = ' AND announcement_id IN (' + ','.join(['%s'] * len(args.announcements)) + ')'
        only_params = tuple(args.announcements)
    if args.scope:
        # 범위 모드: 역할(대표/추가) 구분 없이, 보류(deferred)·미지원으로 표시돼 있던 첨부도 대상에 넣습니다.
        states += ['deferred_attachment', 'unsupported_format']
        where = ('format IN (' + ','.join(['%s'] * len(SCOPE_FORMATS)) + ')'
                 ' AND announcement_id IN (SELECT announcement_id FROM announcements WHERE in_scope = 1)')
        where_params = SCOPE_FORMATS
        # 안에 변환할 파일이 없다고 이미 확인된 ZIP(예: HWP만 든 ZIP)은 다시 시도해도 결과가 같으므로 뺍니다.
        where += " AND NOT (status = 'unsupported_format' AND error_message LIKE 'zip_no_convertible%%')"
    else:
        where, where_params = "role='primary' AND format IN ('pdf','hwpx')", ()
    with conn.cursor() as cur:
        cur.execute('SELECT document_id,announcement_id,filename,format,download_url,status,file_sha256 FROM documents '
                    'WHERE ' + where + ' AND status IN (' +
                    ','.join(['%s']*len(states))+')' + only + ' ORDER BY announcement_id DESC,role DESC,document_id DESC LIMIT %s',
                    where_params+tuple(states)+only_params+(args.limit,))
        docs = cur.fetchall()
    session = requests.Session()
    urls = refreshed_urls(session) if docs else {}
    print(f'대상 {len(docs)}개. 현재 URL 확인 {len(urls)}개. 최대 100개 후 자동 종료.', flush=True)
    started = time.perf_counter()
    context = mp.get_context('spawn')
    process = None
    pipe = None
    results = []

    def start_worker():
        parent, child = context.Pipe()
        worker = context.Process(target=parser_worker, args=(child, str(batch/'parser.log')))
        worker.start(); child.close()
        return worker, parent

    def stop_worker(graceful=False):
        nonlocal process, pipe
        if process:
            # 정상 종료 때는 파서가 자원을 정리할 시간을 줍니다.
            if graceful and process.is_alive():
                try:
                    pipe.send(None)
                    process.join(10)
                except (BrokenPipeError, EOFError, OSError):
                    pass
            if process.is_alive():
                process.terminate(); process.join(5)
                if process.is_alive():
                    process.kill(); process.join()
            else:
                process.join()
            pipe.close(); process = None; pipe = None

    try:
        for index, row in enumerate(docs, 1):
            did = row['document_id']; fmt = row['format']
            path = originals / f'{did}.{fmt}'; output = markdowns / f'{did}.md'
            item = {'document_id':did,'announcement_id':row['announcement_id'],'format':fmt,
                    'started_at':timestamp(),'download_bytes':0}
            t = time.perf_counter()
            url = urls.get(did, row['download_url'])
            try:
                if path.exists():
                    validate_file(path, fmt)
                    item['reused_download'] = True
                else:
                    time.sleep(DOWNLOAD_PAUSE)
                    item['download_bytes'] = fetch_file(session, url, path, fmt)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                conn.ping(reconnect=True)
                with conn.cursor() as cur:
                    cur.execute("UPDATE documents SET local_path=%s,file_sha256=%s,download_url=%s,status='downloaded',error_message=NULL WHERE document_id=%s",
                                (str(path),digest,url,did))
            except (requests.RequestException, ValueError, zipfile.BadZipFile, OSError) as exc:
                code = str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                item.update(status='download_failed',error=code)
            else:
                if process is None:
                    process, pipe = start_worker()
                pipe.send((str(path),fmt,str(output)))
                # 파이프라인 자체 제한 외에 프로세스 전체에도 상한을 둡니다(ZIP은 안에 파일이 여러 개라 600초).
                # (PDF는 긴 문서의 제한 시간이 최대 900초까지 늘어나므로 960초)
                deadline = time.perf_counter()+{'zip': 600, 'pdf': 960}.get(fmt, 180)
                answer = None
                while time.perf_counter() < deadline:
                    if pipe.poll(1):
                        try:answer=pipe.recv()
                        except EOFError:pass
                        break
                    if not process.is_alive():
                        break
                if answer is None:
                    stop_worker()
                    item.update(status='parse_failed',error='worker_timeout_or_exit',usage_incomplete=True)
                else:
                    item.update(answer)
                    if answer['ok']:
                        text = output.read_text(encoding='utf-8')
                        conn.ping(reconnect=True)
                        with conn.cursor() as cur:
                            cur.execute("UPDATE documents SET content_md=%s,status='parsed',error_message=NULL,parsed_at=UTC_TIMESTAMP() WHERE document_id=%s",(text,did))
                        item['status']='parsed'
                    elif str(answer.get('error', '')).startswith('zip_no_convertible_files'):
                        # 변환 도구가 없는 형식만 든 ZIP: 실패가 아니라 "미지원 형식"으로 기록
                        item['status']='unsupported_format'
                    else:
                        item['status']='parse_failed'
            if item['status'] != 'parsed':
                conn.ping(reconnect=True)
                with conn.cursor() as cur:
                    cur.execute('UPDATE documents SET status=%s,error_message=%s WHERE document_id=%s',
                                (item['status'],item.get('error','unknown'),did))
            item['total_seconds']=round(time.perf_counter()-t,2)
            results.append(item)
            # 문서 하나를 마칠 때마다 기록하므로 중단돼도 완료 이력을 확인할 수 있습니다.
            with (batch/'documents.jsonl').open('a',encoding='utf-8') as log:
                log.write(json.dumps(item,ensure_ascii=False)+'\n')
            print(f"[{index}/{len(docs)}] {fmt} {item['status']} {item['total_seconds']}초 | {row['announcement_id']}",flush=True)
    finally:
        stop_worker(graceful=True)
        conn.close();session.close()
        summary={'started_document_count':len(results),'selected_count':len(docs),
                 'status_counts':dict(Counter(r['status'] for r in results)),
                 'elapsed_seconds':round(time.perf_counter()-started,2),
                 'download_mb':round(sum(r['download_bytes'] for r in results)/1024/1024,2),
                 'successful_worker_cpu_seconds':round(sum(r.get('cpu_seconds',0) for r in results),2),
                 'observed_peak_worker_memory_mb':max((r.get('peak_worker_memory_mb',0) for r in results),default=0),
                 'usage_incomplete_count':sum(r.get('usage_incomplete',False) for r in results),
                 'quality_flagged_count':sum(bool(r.get('quality_flags')) for r in results),
                 'external_llm_embedding_api_calls':0,
                 'notes':['CPU·메모리는 응답한 파서 작업 기준입니다. 시간초과 프로세스의 최종 사용량은 포함되지 않습니다.',
                          '최고 메모리는 파서 프로세스 기준이며 전체 시스템 또는 GPU 메모리가 아닙니다.',
                          'parsed는 변환 성공이며 원문 정확성 검증 완료를 의미하지 않습니다.',
                          'Codex 채팅의 사용량·잔여 한도는 이 프로그램에서 측정하지 않습니다.']}
        (batch/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
        print('실행 기록:',batch,flush=True)
        lock.close()


if __name__=='__main__':
    try:
        main()
    except pymysql.MySQLError as exc:
        print(f'DB 오류 번호: {exc.args[0]}',file=sys.stderr);sys.exit(1)
    except (ValueError, OSError) as exc:
        print(type(exc).__name__+': '+str(exc),file=sys.stderr);sys.exit(1)
