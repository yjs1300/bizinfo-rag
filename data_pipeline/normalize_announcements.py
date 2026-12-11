"""공고 테이블의 값을 검색·필터에 쓸 수 있는 모양으로 정리(정규화)합니다.

실행: python normalize_announcements.py
      python normalize_announcements.py --dry-run   (DB를 바꾸지 않고 결과 집계만 출력)

하는 일 (원래 값은 그대로 두고 옆 칸에 정리된 값을 저장합니다)
  1. 신청기간 글자 -> apply_start, apply_end, period_type
  2. 제목 [지역] + 해시태그 + 소관기관 -> announcement_regions 표 (공고 1건에 지역 여러 개 가능)
  3. 제목의 '변경 공고', '재공고' 등 -> notice_kind, revision_type, base_title, supersedes_id
  4. 문의처의 전화번호·이메일 가리기 -> contact_masked
  5. 사업개요 HTML -> 글자(summary_text)
  6. 위 정리 결과의 지문 -> content_hash (다음 단계 증분 갱신에서 사용)
  7. 마감일이 오늘(한국 시간)보다 지난 공고 -> is_active = 0 (지우지 않고 표시만)

순서: load_bizinfo.py로 적재한 뒤 이 프로그램을 실행합니다. 적재를 다시 하면 이것도 다시 실행합니다.

[정규화가 뭔가요? - 비유]
  API가 주는 값은 사람이 읽기 좋게 "글자"로 되어 있습니다. 예) 신청기간 = "예산 소진시까지"
  사람은 읽으면 알지만, 컴퓨터는 "오늘 신청할 수 있는 공고만 보여 줘" 같은 조건을 계산할 수 없습니다.
  그래서 같은 정보를 컴퓨터가 계산할 수 있는 모양(날짜 칸, 종류 코드, 지역 표)으로 "정리"해 옆 칸에 둡니다.
  원래 글자는 지우지 않으므로, 정리 규칙이 틀려도 언제든 다시 정리할 수 있습니다.

[읽는 법] 파일은 위에서부터 1~5번 "정리 규칙" -> "한 건 정리" -> "DB 반영" 순서로 되어 있습니다.
  re.compile(...)로 시작하는 줄은 "정규식"(글자 모양 찾기 규칙)입니다. 바로 위 주석에 예시를 적어 두었습니다.
"""
# 파이썬에 기본으로 들어 있는 도구들입니다(따로 설치할 필요 없음).
import argparse                      # 명령줄 옵션(--dry-run) 읽기
import hashlib                       # 지문(해시) 만들기
import html                          # &amp; 같은 HTML 특수문자를 원래 글자로
import json                          # 결과 요약을 JSON으로 출력·저장
import re                            # 정규식(글자 모양 찾기)
import sys
from collections import Counter      # 개수 세기
from datetime import datetime, timezone
from html.parser import HTMLParser   # HTML에서 글자만 뽑기
from pathlib import Path             # 파일 경로 다루기
from zoneinfo import ZoneInfo        # 한국 시간대

# ---------------------------------------------------------------------------
# 1. 신청기간
# ---------------------------------------------------------------------------
# [1번 규칙의 목적] "2026-12-01 ~ 2026-12-31" 같은 글자에서 시작일·마감일을 뽑아 날짜 칸에 넣습니다.
# 날짜 칸이 있어야 SQL로 "오늘 신청 가능한 공고"를 계산할 수 있습니다.
#   WHERE '2026-12-14' BETWEEN apply_start AND apply_end
# 날짜 모양 찾기: 2026-12-01, 2026.12.1 처럼 "숫자4개 - 숫자 - 숫자"
DATE = re.compile(r'(\d{4})[-.](\d{1,2})[-.](\d{1,2})')

# 날짜가 없는 표현을 종류별로 묶습니다. 위에서부터 먼저 맞는 것을 씁니다.
PERIOD_KEYWORDS = [
    ('until_budget', r'소진'),             # 예산 소진시까지, 예산 소진시 까지
    ('always', r'상시|수시|매월|매년|매주'),  # 상시 접수, 수시 접수, 매월 10일까지(정기 반복)
    ('first_come', r'선착순|선순'),          # 선착순 접수, '선순 마감'(원문 오타)
    ('until_filled', r'완료|마감\s*시|충족'), # 모집 완료시, 모집 마감시, 모집규모 충족시
    ('varies', r'상이'),                    # 세부사업별 상이, 차수별 상이
    ('tbd', r'추후|별도\s*공지'),            # 추후 공지
]


def parse_period(raw):
    """신청기간 글자 하나를 (시작일, 마감일, 종류)로 바꿉니다.

    예) '2026-12-01 ~ 2026-12-31' -> ('2026-12-01', '2026-12-31', 'fixed')
        '예산 소진시까지'          -> (None, None, 'until_budget')
        '세부사업별 상이'          -> (None, None, 'varies')
    """
    text = (raw or '').strip()
    # 글자 안의 날짜를 모두 찾아 '2026-12-01' 모양으로 맞춥니다(한 자리 월·일은 앞에 0을 붙임).
    dates = [f'{y}-{int(m):02d}-{int(d):02d}' for y, m, d in DATE.findall(text)]
    if len(dates) >= 2:
        return dates[0], dates[-1], 'fixed'
    if len(dates) == 1:                       # 날짜 하나만 있으면 마감일로 봅니다.
        return None, dates[0], 'fixed'
    for kind, pattern in PERIOD_KEYWORDS:
        if re.search(pattern, text):
            return None, None, kind
    return None, None, 'unknown'


# ---------------------------------------------------------------------------
# 2. 지역
# ---------------------------------------------------------------------------
# [2번 규칙의 목적] 공고가 어느 지역 기업 대상인지 "지역 표"(announcement_regions)로 만듭니다.
# 공고 1건이 여러 지역일 수 있어서(예: [대구ㆍ경북]) 공고 표의 칸 하나가 아니라 별도 표로 나눕니다.
#   공고 A | 대구
#   공고 A | 경북      <- 한 공고가 두 행
# 이렇게 해 두면 "경북 기업이 신청할 수 있는 공고"를 SQL 한 줄로 정확히 찾을 수 있습니다.
#   WHERE region IN ('경북', '전국')
# 지역을 찾는 순서: ① 제목 앞 [지역] -> ② 해시태그 -> ③ 소관기관 이름 -> ④ 그래도 없으면 전국
REGIONS = ['서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기',
           '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주']
# 여러 지역을 묶어 부르는 표기 -> 실제 시도
REGION_GROUPS = {
    '전남광주': ['전남', '광주'],
    '호남권': ['광주', '전북', '전남'],
    '영남권': ['부산', '대구', '울산', '경북', '경남'],
    '충청권': ['대전', '세종', '충북', '충남'],
    '수도권': ['서울', '인천', '경기'],
    '전국': ['전국'],
}
REGION_GROUPS['비수도권'] = [r for r in REGIONS if r not in ('서울', '인천', '경기')]
# 소관기관 이름 앞부분 -> 시도 (제목에 [지역]이 없을 때만 사용)
ORG_PREFIX = {
    '서울특별시': '서울', '부산광역시': '부산', '대구광역시': '대구', '인천광역시': '인천',
    '광주광역시': '광주', '대전광역시': '대전', '울산광역시': '울산', '세종특별자치시': '세종',
    '경기도': '경기', '강원특별자치도': '강원', '충청북도': '충북', '충청남도': '충남',
    '전북특별자치도': '전북', '전라북도': '전북', '전라남도': '전남', '경상북도': '경북',
    '경상남도': '경남', '제주특별자치도': '제주',
}
# 제목 맨 앞의 [ ] 안 글자를 찾습니다. 예) '[대구ㆍ경북] 2026년 ...' -> '대구ㆍ경북'
TITLE_PREFIX = re.compile(r'^\s*\[([^\]]+)\]')
NATIONAL_THRESHOLD = 10   # 해시태그에 시도가 10개 이상이면 사실상 전국 공고로 봅니다.


def split_label(label):
    """'대구ㆍ경북' -> ['대구', '경북'] / '전남광주' -> ['전남', '광주']"""
    found = []
    for part in re.split(r'[ㆍ·,/\s]+', label):
        part = part.strip()
        if part in REGION_GROUPS:
            found += REGION_GROUPS[part]
        elif part in REGIONS:
            found.append(part)
    return list(dict.fromkeys(found))   # 순서를 지키며 중복 제거


def parse_regions(title, hashtags, organization):
    """공고 한 건의 지역을 찾아 (제목의 [지역] 원래 표기, [(지역, 출처), ...])를 돌려줍니다.

    예) parse_regions('[대구ㆍ경북] 청년 일자리 공고', '', '')
        -> ('대구ㆍ경북', [('대구', 'title'), ('경북', 'title')])
    출처(title/hashtag/organization/default)를 함께 저장해, 나중에 "어디서 판단했는지" 설명할 수 있게 합니다.
    """
    m = TITLE_PREFIX.match(title or '')
    if m:
        label = m.group(1).strip()
        regions = split_label(label)
        if regions:
            return label, [(r, 'title') for r in regions]
    else:
        label = None
    # 제목에 지역이 없으면 해시태그에서 시도 이름을 찾습니다.
    tags = {t.strip() for t in (hashtags or '').split(',')}
    tag_regions = [r for r in REGIONS if r in tags]
    if len(tag_regions) >= NATIONAL_THRESHOLD:
        return label, [('전국', 'hashtag')]
    if tag_regions:
        return label, [(r, 'hashtag') for r in tag_regions]
    # 그래도 없으면 소관기관 이름으로 판단합니다. 예: 경기도 -> 경기
    for prefix, region in ORG_PREFIX.items():
        if (organization or '').startswith(prefix):
            return label, [(region, 'organization')]
    return label, [('전국', 'default')]


# ---------------------------------------------------------------------------
# 3. 변경·정정·재공고
# ---------------------------------------------------------------------------
# [3번 규칙의 목적] "변경 공고", "재공고"처럼 이전 공고를 고친 공고를 표시합니다.
# 원래 공고와 변경 공고가 둘 다 검색되면 답변이 엇갈릴 수 있어서(예: 마감일이 다름),
# 변경 공고임을 표시하고, 데이터 안에 원래 공고가 있으면 연결(supersedes_id)해 둡니다.
# 찾는 모양: '변경 공고', '재공고', '추가 모집 공고', '연장공고' ...
REVISION = re.compile(r'(변경|정정|연장|추가|재)\s*(?:모집\s*)?공고')
# 찾는 모양: '(변경)', '[정정]', '（재공고）' 처럼 괄호 안 표시
REVISION_MARK = re.compile(r'[\[(（]\s*(변경|정정|연장|추가|재공고)\s*[\])）]')


def parse_revision(title):
    """('revision', '재공고', 원래 제목 추정) 또는 ('original', None, 제목)"""
    t = title or ''
    m = REVISION.search(t) or REVISION_MARK.search(t)
    if not m:
        return 'original', None, normalize_title(t)
    word = m.group(1)
    kind = '재공고' if word in ('재', '재공고') else word
    base = REVISION_MARK.sub('', t)
    # '모집 변경 공고' -> '모집 공고', '추가 모집 공고' -> '모집 공고'
    base = REVISION.sub(lambda x: ('모집 ' if '모집' in x.group(0) else '') + '공고', base)
    return 'revision', kind, normalize_title(base)


def normalize_title(t):
    """여러 칸 띄어쓰기를 한 칸으로 줄여 제목 비교가 쉬워지게 합니다."""
    return re.sub(r'\s+', ' ', t).strip()


# ---------------------------------------------------------------------------
# 4. 개인정보 가리기
# ---------------------------------------------------------------------------
# [마스킹 스위치] 2026-12-10 사용자 결정: 공고문의 문의처(기관 전화·이메일)는 공개된 업무 연락처로
# 보호가 필요한 개인정보가 아니라고 판단해 끕니다(False). 그래서 검색·임베딩에 쓰는 글
# (summary_text, 조각)에는 원문 그대로 들어갑니다.
# 나중에 다시 가려야 하면 True로 바꾸고 normalize -> chunk -> embed 순서로 다시 실행하면 됩니다.
# (contact_masked 칸은 참고용으로 계속 가린 값을 저장합니다. 검색·임베딩에는 쓰지 않습니다.)
MASK_PERSONAL = False

# [4번 규칙의 목적] 전화번호·이메일을 가리는 규칙입니다(위 스위치가 True일 때 검색·임베딩 글에 적용).
#   031-1234-5678      -> 031-****-5678   (가운데 자리만 가림: 어느 지역 번호인지는 남김)
#   hong@abc.or.kr     -> ***@abc.or.kr   (기관 주소는 남김)
# 원래 값(contact)은 DB에 그대로 있고, 검색·임베딩·공유에는 가린 값만 씁니다.
# 이 함수는 chunk_documents.py(청크 만들기)에서도 그대로 다시 씁니다.
# 일반 전화·휴대폰: 02-123-4567, 031-1234-5678, 010-1234-5678 (가운데 자리를 가림)
# 앞번호는 02·031·010 같은 2~3자리와 0502·0507 같은 050 안심번호(4자리)를 모두 잡습니다.
# 앞번호 뒤에는 괄호와 띄어쓰기가 함께 올 수도 있습니다. 예) 064) 710-1234
PHONE = re.compile(r'(?<!\d)(0\d{1,2}|050\d)\)?[-.\s]?(\d{3,4})[-.\s]?(\d{4})(?!\d)')
# 대표번호(1588-0000, 1357 등)는 개인 번호가 아니어서 그대로 둡니다.
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)')


def mask_personal(text):
    """전화번호 가운데 자리와 이메일 앞부분을 가립니다. 반환: (가린 글, 가린 개수)"""
    count = 0

    def phone(m):
        nonlocal count
        count += 1
        return f'{m.group(1)}-****-{m.group(3)}'

    def email(m):
        nonlocal count
        count += 1
        return f'***@{m.group(1)}'

    # .sub(바꾸는 함수, 글) = 글에서 규칙에 맞는 부분을 모두 찾아 바꾸는 함수의 결과로 교체
    text = PHONE.sub(phone, text or '')
    text = EMAIL.sub(email, text)
    return text, count


# ---------------------------------------------------------------------------
# 5. 사업개요 HTML -> 글자
# ---------------------------------------------------------------------------
# [5번 규칙의 목적] 사업개요는 웹 페이지용 HTML(<p>, <br> 같은 태그가 섞인 글)입니다.
# 검색·임베딩에는 태그가 방해가 되므로 글자만 남깁니다.
#   '<p>지원대상&nbsp;:<br>소상공인</p>' -> '지원대상 :\n소상공인'
class _TextExtractor(HTMLParser):
    """HTML을 읽으며 글자만 모읍니다. 문단·줄바꿈 태그를 만나면 줄을 바꿉니다."""
    BLOCK = {'p', 'div', 'br', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'table'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self.parts.append('\n')

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(raw):
    """HTML -> 글자. 빈 줄과 겹친 띄어쓰기는 정리합니다."""
    parser = _TextExtractor()
    parser.feed(raw or '')
    text = html.unescape(''.join(parser.parts)).replace('\xa0', ' ')
    lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.splitlines()]
    return '\n'.join(line for line in lines if line)


# ---------------------------------------------------------------------------
# 정리 한 건
# ---------------------------------------------------------------------------
def normalize_row(row):
    """공고 한 건에 1~5번 규칙을 모두 적용한 결과를 사전(dict)으로 돌려줍니다."""
    start, end, ptype = parse_period(row['application_period_raw'])
    label, regions = parse_regions(row['title'], row['hashtags'], row['organization'])
    kind, rtype, base = parse_revision(row['title'])
    contact_masked, contact_hits = mask_personal(row['contact'])
    summary_text, summary_hits = html_to_text(row['summary_html']), 0
    if MASK_PERSONAL:   # 스위치가 켜져 있을 때만 사업개요 글의 전화·이메일을 가립니다.
        summary_text, summary_hits = mask_personal(summary_text)
    # [6. 지문(content_hash)] 주요 내용을 이어 붙여 SHA-256 지문을 만듭니다.
    # 다음에 다시 수집했을 때 지문이 같으면 "안 바뀐 공고", 다르면 "바뀐 공고"로 보고
    # 바뀐 공고만 청크·임베딩을 다시 만듭니다(증분 갱신). 지문은 글이 한 글자만 바뀌어도 완전히 달라집니다.
    fingerprint = '|'.join(str(x) for x in [
        row['title'], summary_text, row['target'], row['application_period_raw'],
        row['organization'], row['executing_agency'], row['application_method'], contact_masked])
    return {
        'announcement_id': row['announcement_id'],
        'summary_text': summary_text,
        'apply_start': start, 'apply_end': end, 'period_type': ptype,
        'region_label': label, 'regions': regions,
        'notice_kind': kind, 'revision_type': rtype, 'base_title': base[:500],
        'contact_masked': contact_masked,
        'content_hash': hashlib.sha256(fingerprint.encode('utf-8')).hexdigest(),
        'masked_count': contact_hits + summary_hits,
    }


def link_revisions(rows, normalized):
    """변경 공고마다 같은 기관·같은 원래 제목의 더 이른 공고를 찾아 연결합니다."""
    by_key = {}
    for row in rows:
        n = normalized[row['announcement_id']]
        if n['notice_kind'] == 'original':
            by_key.setdefault((row['organization'], n['base_title']), []).append(row)
    links = {}
    for row in rows:
        n = normalized[row['announcement_id']]
        if n['notice_kind'] != 'revision':
            continue
        candidates = [r for r in by_key.get((row['organization'], n['base_title']), [])
                      if r['source_created_at'] <= row['source_created_at']]
        if candidates:
            links[row['announcement_id']] = max(candidates, key=lambda r: r['source_created_at'])['announcement_id']
    return links


def summarize(normalized, links):
    """확인용 숫자 요약(--dry-run 때 화면에 나오는 숫자)을 만듭니다."""
    items = list(normalized.values())
    region_rows = [r for n in items for r in n['regions']]
    return {
        'announcements': len(items),
        'period_type': dict(Counter(n['period_type'] for n in items).most_common()),
        'region_source': dict(Counter(src for n in items for _, src in n['regions'][:1]).most_common()),
        'region_rows': len(region_rows),
        'region_counts': dict(Counter(r for r, _ in region_rows).most_common()),
        'multi_region_announcements': sum(1 for n in items if len(n['regions']) > 1),
        'revisions': sum(1 for n in items if n['notice_kind'] == 'revision'),
        'revision_types': dict(Counter(n['revision_type'] for n in items if n['revision_type']).most_common()),
        'revisions_linked_to_original': len(links),
        'masked_values': sum(n['masked_count'] for n in items),
        'empty_summary_text': sum(1 for n in items if not n['summary_text']),
    }


# ---------------------------------------------------------------------------
# DB 반영
# ---------------------------------------------------------------------------
# DB에서 읽어 올 원래 값 칸들
SOURCE_COLUMNS = ['announcement_id', 'title', 'organization', 'executing_agency', 'target',
                  'application_period_raw', 'summary_html', 'application_method', 'contact',
                  'hashtags', 'source_created_at']


def main():
    """전체 흐름: DB 연결 -> (실제 반영이면 칸 추가) -> 공고 읽기 -> 정리 -> (실제 반영이면 저장) -> 요약 출력"""
    import os
    import pymysql
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='DB를 바꾸지 않고 집계만 출력')
    args = parser.parse_args()
    # .env 파일에서 DB 비밀번호를 읽습니다(화면·파일에 절대 출력하지 않음).
    load_dotenv(root / '.env')
    password = os.getenv('DB_PASSWORD')
    if not password:
        raise ValueError('DB_PASSWORD 설정이 없습니다.')
    conn = pymysql.connect(host=os.getenv('DB_HOST', '127.0.0.1'), port=int(os.getenv('DB_PORT', '3380')),
                           user=os.getenv('DB_USER', 'manager'), password=password,
                           database=os.getenv('DB_NAME', 'support_rag'), charset='utf8mb4',
                           autocommit=False, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cur:
            # 다른 프로그램(DB 도구 등)이 표를 붙잡고 있으면 무한정 기다리지 않고 30초 뒤 오류로 알려 줍니다.
            cur.execute('SET SESSION lock_wait_timeout = 30')
            cur.execute('SET SESSION innodb_lock_wait_timeout = 30')
            if not args.dry_run:
                # 칸·표 추가는 여러 번 실행해도 안전합니다(IF NOT EXISTS).
                ddl = (root / 'schema_v2_normalize.sql').read_text(encoding='utf-8')
                ddl = '\n'.join(l for l in ddl.splitlines() if not l.lstrip().startswith('--'))
                for statement in ddl.split(';'):
                    if statement.strip():
                        cur.execute(statement)
            cur.execute(f"SELECT {', '.join(SOURCE_COLUMNS)} FROM announcements")
            rows = cur.fetchall()
            if not rows:
                raise ValueError('announcements가 비어 있습니다. load_bizinfo.py를 먼저 실행하세요.')
            normalized = {r['announcement_id']: normalize_row(r) for r in rows}
            links = link_revisions(rows, normalized)
            report = summarize(normalized, links)

            if not args.dry_run:
                # 트랜잭션 시작: 여기부터 commit()까지는 "전부 성공 아니면 전부 취소"입니다.
                # 중간에 오류가 나면 아래 except에서 rollback()으로 모두 되돌립니다.
                conn.begin()
                now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
                update = ('UPDATE announcements SET summary_text=%s, apply_start=%s, apply_end=%s, period_type=%s, '
                          'region_label=%s, notice_kind=%s, revision_type=%s, base_title=%s, supersedes_id=%s, '
                          'contact_masked=%s, content_hash=%s, normalized_at=%s WHERE announcement_id=%s')
                values = [(n['summary_text'], n['apply_start'], n['apply_end'], n['period_type'],
                           n['region_label'], n['notice_kind'], n['revision_type'], n['base_title'],
                           links.get(aid), n['contact_masked'], n['content_hash'], now, aid)
                          for aid, n in normalized.items()]
                # 200건씩 묶어서 보냅니다(한 번에 1,000건을 보내는 것보다 안정적).
                for i in range(0, len(values), 200):
                    cur.executemany(update, values[i:i + 200])
                # 지역은 지우고 다시 넣습니다. 공고가 바뀌어도 항상 최신 규칙 결과만 남습니다.
                cur.execute('DELETE FROM announcement_regions')
                region_values = [(aid, region, src) for aid, n in normalized.items() for region, src in n['regions']]
                for i in range(0, len(region_values), 500):
                    cur.executemany('INSERT INTO announcement_regions (announcement_id, region, source) VALUES (%s,%s,%s)',
                                    region_values[i:i + 500])
                # 7. 마감 표시: 마감일이 오늘(한국 날짜)보다 지난 공고만 0, 나머지는 1
                today = datetime.now(ZoneInfo('Asia/Seoul')).date()
                cur.execute("UPDATE announcements SET is_active = "
                            "CASE WHEN period_type = 'fixed' AND apply_end < %s THEN 0 ELSE 1 END", (today,))
                cur.execute('SELECT SUM(is_active = 1) AS active, SUM(is_active = 0) AS closed FROM announcements')
                state = cur.fetchone()
                report['active'] = int(state['active'] or 0)
                report['closed'] = int(state['closed'] or 0)
                report['today'] = str(today)
                # 커밋 전 확인: 모든 공고가 정리되었고 지역이 하나 이상 있는지
                cur.execute('SELECT COUNT(*) AS n FROM announcements WHERE normalized_at IS NULL OR normalized_at <> %s', (now,))
                if cur.fetchone()['n']:
                    raise ValueError('정리되지 않은 공고가 있습니다.')
                cur.execute('SELECT COUNT(*) AS n FROM announcements a LEFT JOIN announcement_regions r '
                            'ON r.announcement_id=a.announcement_id WHERE r.announcement_id IS NULL')
                if cur.fetchone()['n']:
                    raise ValueError('지역이 없는 공고가 있습니다.')
                conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    report['mode'] = 'dry-run (DB 변경 없음)' if args.dry_run else 'DB 반영 완료'
    if not args.dry_run:
        # 실행 기록을 data/normalize_runs/<시각>/summary.json에 남깁니다(조치 기록·보고서용).
        out = root / 'data' / 'normalize_runs' / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M%S')
        out.mkdir(parents=True, exist_ok=True)
        (out / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        report['saved_to'] = str(out)
    print(json.dumps(report, ensure_ascii=False, indent=2))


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
        # DB 오류 메시지에 본문이 섞일 수 있어 종류와 번호만 출력합니다.
        print(f'{type(exc).__name__}: {getattr(exc, "args", [""])[0]}', file=sys.stderr)
        sys.exit(1)
