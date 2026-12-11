"""기업마당 API에서 실제 공고 정보와 첨부파일 목록을 수집하는 프로그램.

실행 예시: python collect_bizinfo.py --limit 1000

처리 순서:
    인증키 읽기 → API 요청 → 공고 ID 확인 → 실행 폴더 생성 → 자료 저장

저장 파일:
    api_response.json       : 서버가 반환한 원본 응답 (재처리·확인용)
    announcements.csv       : 공고 1개당 1행 (제목, 기관, 기간, 사업개요 등)
    documents.csv           : 첨부문서 1개당 1행 (공고 ID, 파일명, 다운로드 주소 등)
    collection_summary.json : 이번 실행의 건수·중복·파일 형식 집계

주의:
    이 프로그램은 첨부파일 다운로드, Markdown 변환, DB 적재를 하지 않습니다.
    API의 사업개요는 HTML 원문(summary_html)으로 보존합니다.
    CSV는 사람이 확인하고 DB에 넘기기 위한 중간 자료이며 필수 저장 형식은 아닙니다.
"""

# 1. 파이썬 기본 기능: 실행 옵션, CSV·JSON 파일, 날짜, 경로 등을 다룹니다.
import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, parse_qs, urlencode
from zoneinfo import ZoneInfo

# 2. 설치된 외부 패키지: HTTP 통신, .env 읽기, 일시적 통신 오류 재시도.
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 요청을 보낼 기업마당 공식 API 주소. 인증키는 이 코드에 넣지 않습니다.
ENDPOINT = 'https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do'


def records(data):
    """API 응답에서 공고 목록(list)을 꺼냅니다. 응답의 포장 구조 차이를 처리합니다."""
    # 실제 응답은 {"jsonArray": [공고들]} 형태입니다.
    # 목록만 바로 반환되는 경우에도 같은 코드로 사용할 수 있게 합니다.
    node = data.get('jsonArray', data) if isinstance(data, dict) else data
    if isinstance(node, dict):
        node = node.get('item', node.get('items'))

    # 공고가 하나여서 객체 하나로 들어왔을 때도 목록으로 통일합니다.
    if isinstance(node, dict) and ('pblancId' in node or 'seq' in node):
        node = [node]

    # 인증 실패 메시지 등을 공고 데이터로 잘못 저장하지 않도록 검사합니다.
    if not isinstance(node, list) or any(not isinstance(x, dict) for x in node):
        raise ValueError('공고 목록 응답이 아닙니다. 인증 상태와 API 응답을 확인하세요.')
    return node


def save_csv(path, rows, fields):
    """딕셔너리 목록을 표 형태의 CSV 파일로 저장합니다."""
    # utf-8-sig: Excel에서 한글을 열 때의 호환성을 고려한 인코딩입니다.
    # newline='': CSV 모듈이 줄바꿈을 처리하도록 합니다.
    # 본문에 쉼표·줄바꿈이 있어도 csv 모듈이 따옴표로 감싸 한 셀로 보존합니다.
    with path.open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()    # 첫 행: 컬럼 이름
        writer.writerows(rows)  # 이후 행: 실제 자료


def document_rows(item, aid):
    """공고 한 개의 첨부 정보를 문서별 행으로 분리합니다. aid는 공고 ID입니다."""
    rows = []

    # primary: 대표 공고문, attachment: 신청서·지침 등 추가 첨부.
    # nk는 파일명 필드, uk는 다운로드 주소 필드입니다.
    for role, nk, uk in [
        ('primary', 'printFileNm', 'printFlpthNm'),
        ('attachment', 'fileNm', 'flpthNm'),
    ]:
        # 현재 API는 여러 파일명과 주소를 각각 @로 연결해서 반환합니다.
        # 같은 순서의 파일명과 주소를 하나의 문서로 연결합니다.
        names = str(item.get(nk) or '').split('@') if item.get(nk) else []
        urls = str(item.get(uk) or '').split('@') if item.get(uk) else []
        for i in range(max(len(names), len(urls))):
            name = names[i] if i < len(names) else ''
            url = urls[i] if i < len(urls) else ''

            # 주소를 서버·경로·조회조건으로 나눕니다.
            parts = urlparse(url)
            query = parse_qs(parts.query)

            # 기업마당 파일 ID와 순번이 있으면 그것으로 문서 정체성을 구분합니다.
            # downloadToken은 재수집 때 달라질 수 있어 ID 계산에서 제외합니다.
            # 파일 식별자가 없는 주소는 다른 쿼리까지 지워 합쳐지지 않도록 보존합니다.
            if 'atchFileId' in query and 'fileSn' in query:
                stable_query = urlencode({k: query[k][0] for k in ('atchFileId', 'fileSn')})
            else:
                stable_query = urlencode({k: v for k, v in query.items() if k != 'downloadToken'}, doseq=True)
            stable_url = parts._replace(query=stable_query, fragment='').geturl()
            identity = f'{aid}|{stable_url}' if url else f'{aid}|{role}|{i}|{name}'

            # 확장자로 현재 처리 가능한 형식을 구분합니다.
            # 다운로드 후 파일 내용이 확장자와 일치하는지도 별도로 확인해야 합니다.
            ext = Path(name).suffix.lower()
            if not url:
                status = 'missing_url'           # 주소 누락
            elif ext not in {'.pdf', '.hwpx'}:
                status = 'unsupported_format'   # 현재 변환 범위 밖 (HWP·ZIP 등)
            elif role == 'primary':
                status = 'pending_download'     # 대표 공고문: 다운로드 예정
            else:
                status = 'deferred_attachment'  # 추가 첨부: 목록만 보관, 처리 후순위

            rows.append({
                # SHA-256은 동일한 식별 정보에 동일한 ID를 부여합니다.
                # 파일 내용의 해시가 아니라, 문서 관리용 ID입니다.
                'document_id': hashlib.sha256(identity.encode()).hexdigest(),
                'announcement_id': aid,  # 공고 테이블과 연결하는 값
                'role': role,
                'filename': name,
                'format': ext.lstrip('.'),
                'download_url': url,      # 실제 다운로드에는 토큰 포함 원래 주소 사용
                'status': status,
            })

    # 동일한 다운로드 대상이 두 역할로 반복되면 대표 공고문 정보를 우선합니다.
    # 역순으로 넣은 뒤 같은 ID를 덮어써서 앞쪽 primary가 최종적으로 남게 합니다.
    return list({r['document_id']: r for r in reversed(rows)}.values())


def main():
    """명령줄에서 실행할 전체 수집 절차입니다."""
    # 3. 실행 옵션 읽기. --limit 300으로 실행하면 다시 300건만 수집할 수 있습니다.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=1000, help='수집할 최대 공고 수 (기본 1000)')
    parser.add_argument('--project-dir', type=Path, default=Path(__file__).resolve().parent,
                        help='기본값은 이 프로그램이 있는 폴더')
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('--limit은 1 이상이어야 합니다.')

    # 4. 기존 .env 파일의 API 인증키를 읽습니다. 화면이나 결과 파일에 출력하지 않습니다.
    root = args.project_dir.resolve()
    load_dotenv(root / '.env')
    key = os.getenv('BIZINFO_API_KEY')
    if not key:
        raise ValueError('BIZINFO_API_KEY 설정이 없습니다.')

    # 5. API에 요청할 조건입니다. 현재는 지역·분야 필터 없이 반환 순서를 사용합니다.
    params = {'crtfcKey': key, 'dataType': 'json', 'searchCnt': args.limit}
    session = requests.Session()
    # 서버 혼잡 등 일시적인 오류에만 최대 2회 재시도합니다.
    retry = Retry(total=2, backoff_factor=1,
                  status_forcelist=[429, 500, 502, 503, 504], allowed_methods=['GET'])
    session.mount('https://', HTTPAdapter(max_retries=retry))
    try:
        # 연결 대기 10초, 응답 데이터를 읽는 대기 90초로 제한합니다.
        response = session.get(ENDPOINT, params=params, timeout=(10, 90))
    except requests.RequestException:
        # 원래 오류 문자열에는 인증키가 포함된 URL이 있을 수 있어 그대로 출력하지 않습니다.
        raise RuntimeError('API 연결 실패: 네트워크 또는 서버 상태를 확인하세요.') from None
    if response.status_code != 200:
        raise RuntimeError(f'API HTTP 상태: {response.status_code}')
    try:
        data = response.json()  # JSON 응답을 파이썬 자료형으로 해석
    except ValueError:
        raise RuntimeError('API가 JSON 응답을 반환하지 않았습니다.') from None
    items = records(data)
    if not items:
        raise ValueError('응답 공고가 0건입니다. 적재 자료를 만들지 않았습니다.')

    # 6. 공고 ID를 기준으로 중복을 제거합니다. ID가 없으면 연결할 수 없어 제외·집계합니다.
    unique = {}
    missing = 0
    duplicates = 0
    for item in items:
        aid = str(item.get('pblancId') or item.get('seq') or '').strip()
        if not aid:
            missing += 1
            continue
        if aid in unique:
            duplicates += 1
        unique[aid] = item  # 같은 ID가 반복되면 마지막 응답 내용을 유지
    selected = list(unique.items())[:args.limit]
    if not selected:
        raise ValueError('공고 ID가 있는 유효 자료가 없습니다.')

    # 7. 실행할 때마다 새 폴더를 만듭니다. 기존 300건 자료를 덮어쓰지 않습니다.
    now = datetime.now(ZoneInfo('Asia/Seoul'))
    dest = root / 'data' / 'runs' / now.strftime('%Y%m%d_%H%M%S_%f')
    dest.mkdir(parents=True, exist_ok=False)
    # 원본 응답은 정리하기 전 그대로 보관하여 추후 필드 추가·오류 확인에 사용합니다.
    (dest / 'api_response.json').write_bytes(response.content)

    # 8. 왼쪽은 우리가 사용할 컬럼명, 오른쪽은 API의 원래 필드명입니다.
    # 이 매핑은 이름만 정리합니다. 날짜나 HTML 본문을 임의로 해석·변환하지 않습니다.
    fields = {
        'title': 'pblancNm',                         # 공고명
        'organization': 'jrsdInsttNm',               # 소관기관
        'executing_agency': 'excInsttNm',            # 수행기관
        'category': 'pldirSportRealmLclasCodeNm',     # 지원분야 대분류
        'subcategory': 'pldirSportRealmMlsfcCodeNm',  # 지원분야 중분류
        'target': 'trgetNm',                         # 지원대상
        'application_period_raw': 'reqstBeginEndDe', # 신청기간 원문
        'summary_html': 'bsnsSumryCn',               # 사업개요 HTML (Markdown 변환 전)
        'application_method': 'reqstMthPapersCn',     # 신청방법
        'contact': 'refrncNm',                       # 문의처
        'source_url': 'pblancUrl',                   # 원문 공고 링크
        'hashtags': 'hashtags',                     # 해시태그
        'source_created_at': 'creatPnttm',           # 원본 등록일
        'source_updated_at': 'updtPnttm',            # 원본 수정일
    }
    announcements = []
    documents = []
    for aid, item in selected:
        row = {'announcement_id': aid}
        for column, api_field in fields.items():
            row[column] = item.get(api_field) or ''
        row['collected_at'] = now.isoformat()  # 수집 시각 (원본 등록일과 별개)
        if not row['source_url']:
            row['source_url'] = item.get('link') or ''
        if not row['title']:
            row['title'] = item.get('title') or ''
        announcements.append(row)
        documents.extend(document_rows(item, aid))

    # 9. 공고는 1행, 첨부는 파일마다 1행으로 저장합니다.
    # 공고 하나에 첨부가 여러 개 있어, 표를 분리해야 공고 정보의 반복 저장을 줄일 수 있습니다.
    save_csv(dest / 'announcements.csv', announcements, ['announcement_id', *fields, 'collected_at'])
    save_csv(dest / 'documents.csv', documents,
             ['document_id', 'announcement_id', 'role', 'filename', 'format', 'download_url', 'status'])

    # 10. Counter로 형식별·분야별 개수를 집계합니다. 전체 데이터를 다시 열지 않고 점검할 수 있습니다.
    report = {
        'collected_at': now.isoformat(),
        'requested_count': args.limit,
        'response_count': len(items),
        'saved_announcements': len(announcements),
        'duplicate_ids': duplicates,
        'missing_ids': missing,
        'api_reported_total': items[0].get('totCnt'),
        'documents': len(documents),
        'formats': dict(Counter(r['format'] or 'unknown' for r in documents)),
        'document_status': dict(Counter(r['status'] for r in documents)),
        'categories': dict(Counter(r['category'] for r in announcements)),
        'selection': 'API 반환 순서 기준. 전체 모집단을 대표하는 무작위 표본은 아닙니다.',
        'scope': 'API 정보와 첨부목록 수집 완료. 다운로드·Markdown 변환·DB 적재는 별도 단계입니다.',
        'warnings': [
            '다운로드 URL은 만료될 수 있으므로 다운로드 시 재수집이 필요할 수 있습니다.',
            '신청기간은 원문 문자열을 보존하며 자동 날짜 해석은 아직 하지 않습니다.',
        ],
    }
    (dest / 'collection_summary.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print('저장 위치:', dest)


# 다른 파일에서 import할 때는 수집하지 않고, 직접 실행했을 때만 main()을 호출합니다.
if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)  # 종료번호 1: 작업 실패. 성공하면 기본적으로 0으로 끝납니다.
