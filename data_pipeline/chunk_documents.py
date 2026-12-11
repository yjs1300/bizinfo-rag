"""공고문을 검색하기 좋은 크기의 조각(청크)으로 잘라 document_chunks 표에 저장합니다.

실행: python chunk_documents.py --dry-run   (DB를 바꾸지 않고 몇 조각이 나오는지만 출력)
      python chunk_documents.py             (실제로 DB에 저장)

[비유로 이해하기]
  두꺼운 책에서 원하는 내용을 찾으려면 목차(섹션 제목)와 쪽 번호가 있어야 합니다.
  이 프로그램은 공고문을 "섹션 단위의 작은 카드"로 잘라, 카드마다
  어느 공고의 어느 섹션인지 적어 둡니다. 다음 단계(임베딩)에서 카드마다
  "뜻을 나타내는 숫자 목록(벡터)"을 만들어, 질문과 뜻이 비슷한 카드를 찾게 됩니다.

[하는 일]
  1. 첨부 공고문 98개(Markdown)를 읽습니다. (마스킹 스위치 MASK_PERSONAL이 켜져 있으면 전화·이메일을 가림. 현재 꺼짐)
  2. 섹션 제목(#, □, 1., 표 한 칸짜리 제목 등)이 나오면 새 카드를 시작합니다.
  3. 카드 하나는 최대 약 1,000자. 넘으면 줄 단위로 나누고, 앞 카드 끝 약 100자를
     다음 카드 앞에 겹쳐 붙입니다(문맥이 끊기지 않게).
  4. 표는 되도록 통째로 한 카드에 담고, 너무 크면 행 단위로 나누되 머리글 행을 반복합니다.
  5. API 사업개요는 공고 1,000건 모두 카드 1장씩 만듭니다(첨부 없는 공고도 검색되게).
  6. 카드마다 머리표 '공고: 공고명 | 섹션: 섹션 제목'을 붙인 embed_text를 만듭니다(임베딩 입력).

[주의] 이 단계는 "자르기"만 합니다. 임베딩 모델(KURE-v1)은 아직 쓰지 않습니다.
       모델은 다음 단계(③ 임베딩)에서 이 표의 embed_text를 읽어 사용합니다.

순서: normalize_announcements.py(정규화) 다음에 실행합니다. 여러 번 실행해도 안전합니다.
"""
import argparse
import hashlib
import html
import json
import re
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# 정규화 단계에서 만든 "전화번호·이메일 가리기" 함수를 그대로 다시 씁니다.
# 같은 규칙을 한 곳에서만 관리해야, 규칙을 고칠 때 두 군데가 어긋나지 않습니다.
from normalize_announcements import MASK_PERSONAL, mask_personal   # 마스킹 스위치(현재 꺼짐)도 함께 가져옵니다.

# ---------------------------------------------------------------------------
# 0. 조각 크기 설정 (숫자를 바꾸면 조각 크기가 바뀝니다)
# ---------------------------------------------------------------------------
MAX_CHARS = 1000      # 카드 한 장의 최대 글자 수(대략 A4 반쪽)
OVERLAP_CHARS = 100   # 긴 글을 나눌 때 앞 카드 끝에서 가져와 겹칠 글자 수
MIN_CHARS = 200       # 이보다 짧은 섹션은 다음 섹션과 한 카드로 합칩니다(너무 잘게 쪼개지지 않게)

# ---------------------------------------------------------------------------
# 1. 섹션 제목 알아보기
# ---------------------------------------------------------------------------
# 공고문에서 "여기부터 새 섹션"이라는 표시들입니다. 98개 문서를 분석해 정했습니다.
#   예) "## 1. 전시회 개요"   (PDF 변환본에 많음: # 기호가 제목 표시)
#       "□ 신청자격"          (HWPX 변환본에 많음: 네모 기호)
#       "Ⅱ. 지원내용"          (로마 숫자)
#       "3. 신청방법"          (짧은 번호 줄)
MD_HEADING = re.compile(r'^#{1,6}\s+(.+)$')
BOX_HEADING = re.compile(r'^[□■◆◇▣◈]\s*(.+)$')
ROMAN_HEADING = re.compile(r'^([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\.?\s*\S.*)$')
NUMBER_HEADING = re.compile(r'^(\d{1,2}\.\s*\S.*)$')

PAGE_BREAK = re.compile(r'^<!--\s*page-break\s*-->$')   # PDF 변환본의 "쪽 넘김" 표시
IMAGE_MARK = re.compile(r'^<!--\s*image\s*-->$')         # 그림 자리 표시(글이 없으므로 버림)
TABLE_SEPARATOR = re.compile(r'^\|?\s*:?-{3,}')          # 표의 "| --- | --- |" 구분선


def heading_of(line):
    """줄이 섹션 제목이면 제목 글자를, 아니면 None을 돌려줍니다.

    예) heading_of('## 1. 전시회 개요') -> '1. 전시회 개요'
        heading_of('□ 신청자격')        -> '신청자격'
        heading_of('ㅇ 공고일 현재 ...') -> None (본문)
    """
    m = MD_HEADING.match(line)
    if m:
        # PDF 변환 과정에서 글머리 기호가 'm' 글자로 바뀐 경우가 있어 떼어 냅니다. 예) '## m 전시개요'
        title = re.sub(r'^m\s+', '', m.group(1).strip())
        return title if 0 < len(title) <= 80 else None
    m = BOX_HEADING.match(line)
    if m and len(m.group(1)) <= 60:
        return m.group(1).strip()
    m = ROMAN_HEADING.match(line)
    if m and len(line) <= 40:
        return m.group(1).strip()
    m = NUMBER_HEADING.match(line)
    # 번호 줄은 본문 목록("1. 사업자등록증 사본 1부")일 수도 있어, 짧고 문장으로 끝나지 않을 때만 제목으로 봅니다.
    if m and len(line) <= 30 and not line.rstrip().endswith(('다.', '다', '함', '음')):
        return m.group(1).strip()
    return None


def table_title(rows):
    """한 줄짜리 작은 표가 사실은 섹션 제목인 경우를 알아봅니다(HWPX에 많음).

    예) | 1 |  | 사업개요 |      ->  '1 사업개요'
        | --- | --- | --- |
    진짜 표(머리글 + 내용 행이 있는 표)는 None을 돌려줍니다.
    """
    body = [r for r in rows if not TABLE_SEPARATOR.match(r)]
    if len(body) != 1:
        return None
    cells = [c.strip() for c in body[0].strip().strip('|').split('|') if c.strip()]
    text = ' '.join(cells)
    if 1 <= len(cells) <= 3 and 0 < len(text) <= 40 and '<br>' not in text:
        return text
    return None


# ---------------------------------------------------------------------------
# 2. Markdown을 "부품"으로 나누기
# ---------------------------------------------------------------------------
def tidy_table_line(line):
    """표 줄의 늘어진 채움 글자를 줄입니다(내용 글자는 그대로).

    변환 도구(docling)는 표 칸 너비를 맞추려고 '-'와 공백을 수백 개씩 채워 넣습니다.
      예) |-------------------------------|------|   ->  |---|---|
          | 구분          | 지원금       |       ->  | 구분 | 지원금 |
    2026-12-11: 이 채움 글자 때문에 3,280자짜리 조각이 생겨 추가했습니다(docs/조치기록.md 12/11).
    """
    if not line.startswith('|'):
        return line
    if TABLE_SEPARATOR.match(line):
        return re.sub(r':?-{3,}:?', '---', re.sub(r'[ \t]+', '', line))
    return re.sub(r'[ \t]{2,}', ' ', line)


def to_units(markdown):
    """Markdown 글을 차례대로 부품 목록으로 바꿉니다.

    부품 종류
      ('page', None)        : 쪽 넘김
      ('heading', 제목, 원래 줄) : 섹션 제목
      ('text', 줄)          : 본문 한 줄
      ('table', [행, 행, ...]) : 연속된 표 줄 묶음
    """
    units = []
    lines = [tidy_table_line(l.strip()) for l in markdown.replace('\r\n', '\n').split('\n')]
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or IMAGE_MARK.match(line):
            i += 1
            continue
        if PAGE_BREAK.match(line):
            units.append(('page', None))
            i += 1
            continue
        if line.startswith('|'):
            # '|'로 시작하는 줄이 이어지는 동안은 한 표입니다.
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip())
                i += 1
            title = table_title(rows)
            if title:
                units.append(('heading', title, rows[0]))
            else:
                units.append(('table', rows))
            continue
        title = heading_of(line)
        if title:
            units.append(('heading', title, line))
        else:
            units.append(('text', line))
        i += 1
    return units


def split_long_text(text, limit):
    """한 줄이 limit보다 길면 문장 끝(. 다 등)에서 나누고, 그래도 길면 글자 수로 자릅니다."""
    if len(text) <= limit:
        return [text]
    sentences = re.split(r'(?<=[.!?다])\s+', text)
    pieces, current = [], ''
    for s in sentences:
        while len(s) > limit:                      # 문장 하나가 너무 긴 경우: 강제로 자름
            if current:
                pieces.append(current)
                current = ''
            pieces.append(s[:limit])
            s = s[limit:]
        if current and len(current) + 1 + len(s) > limit:
            pieces.append(current)
            current = s
        else:
            current = f'{current} {s}'.strip()
    if current:
        pieces.append(current)
    # 글자·숫자가 하나도 없는 조각(예: 표 끝의 '|' 한 글자)은 따로 두지 않고 앞 조각에 붙입니다.
    merged = []
    for p in pieces:
        if merged and not re.search(r'\w', p):
            merged[-1] = f'{merged[-1]} {p}'
        else:
            merged.append(p)
    return merged


def split_table(rows, limit):
    """큰 표를 행 단위로 나눕니다. 나눈 조각마다 머리글 행(첫 행 + 구분선)을 다시 붙입니다.

    예) 머리글 | 분야 | 지원내용 | 이 모든 조각의 맨 위에 반복되어,
        조각만 봐도 각 칸이 무슨 뜻인지 알 수 있습니다.
    """
    header = rows[:2] if len(rows) > 1 and TABLE_SEPARATOR.match(rows[1]) else rows[:1]
    header_text = '\n'.join(header)
    if len(header_text) > limit // 3:
        # 머리글 행 자체가 너무 길면(카드의 1/3 이상) 반복하지 않고 보통 행처럼 다룹니다.
        # 그렇지 않으면 머리글 반복 때문에 카드가 지나치게 길어집니다.
        header, header_text = [], ''
    pieces, current = [], []
    room = max(limit - len(header_text) - 1, 200)   # 머리글을 빼고 남는 자리
    for row in rows[len(header):]:
        # 행 하나가 혼자서도 너무 길면 글자 수로 자릅니다(HWPX의 거대한 칸).
        for part in split_long_text(row, room):
            if current and len('\n'.join(current)) + 1 + len(part) > room:
                pieces.append('\n'.join(header + current))
                current = []
            current.append(part)
    if current:
        pieces.append('\n'.join(header + current))
    return pieces or [header_text]


# ---------------------------------------------------------------------------
# 3. 부품을 카드(청크)로 묶기
# ---------------------------------------------------------------------------
def make_chunks(markdown):
    """Markdown 한 문서를 카드 목록으로 바꿉니다.

    돌려주는 값: [{'section_title', 'chunk_type', 'content', 'page_no'}, ...]
    """
    units = to_units(markdown)
    has_pages = any(u[0] == 'page' for u in units)   # 쪽 넘김 표시가 있는 문서만 쪽 번호를 적습니다.
    chunks = []

    # 지금 만들고 있는 카드의 상태
    state = {
        'parts': [],          # [(종류, 글), ...]  종류: text 또는 table
        'titles': [],         # 이 카드에 들어간 섹션 제목들
        'page': 1,            # 지금 읽고 있는 쪽
        'start_page': None,   # 이 카드가 시작된 쪽
    }
    current_title = None      # 가장 최근에 본 섹션 제목(카드가 바뀌어도 이어짐)

    def size():
        return sum(len(t) + 1 for _, t in state['parts'])

    def add(kind, text):
        if not state['parts']:
            state['start_page'] = state['page']
        state['parts'].append((kind, text))

    def flush(overlap=False):
        """지금까지 모은 부품으로 카드 한 장을 완성합니다."""
        if not state['parts']:
            return
        content = '\n'.join(t for _, t in state['parts']).strip()
        table_chars = sum(len(t) for k, t in state['parts'] if k == 'table')
        titles = list(dict.fromkeys(t for t in state['titles'] if t))   # 중복 제거
        chunks.append({
            'section_title': ' / '.join(titles)[:300] or None,
            'chunk_type': 'table' if table_chars * 2 > len(content) else 'text',
            'content': content,
            'page_no': state['start_page'] if has_pages else None,
        })
        # 겹치기: 긴 글을 중간에서 나눌 때만, 앞 카드의 마지막 줄들(약 100자)을 다음 카드에 미리 넣습니다.
        carry = []
        if overlap:
            total = 0
            for kind, text in reversed(state['parts']):
                if kind != 'text' or total >= OVERLAP_CHARS:
                    break
                if len(text) > OVERLAP_CHARS:              # 마지막 줄이 길면 끝부분 100자만
                    cut = text[-OVERLAP_CHARS:]
                    text = cut[cut.find(' ') + 1:] if ' ' in cut else cut
                carry.insert(0, ('text', text))
                total += len(text)
        state['parts'] = []
        state['titles'] = [current_title] if current_title else []
        state['start_page'] = None
        for kind, text in carry:
            add(kind, text)

    for unit in units:
        kind = unit[0]
        if kind == 'page':
            state['page'] += 1

        elif kind == 'heading':
            _, title, raw = unit
            # 새 섹션 시작: 지금 카드가 충분히 길면 마감하고 새 카드를 엽니다.
            # 너무 짧으면(200자 미만) 마감하지 않고 다음 섹션과 같은 카드에 담습니다.
            if size() >= MIN_CHARS:
                flush()
                current_title = title
                state['titles'] = [title]
            else:
                current_title = title
                state['titles'].append(title)
            add('text', raw)

        elif kind == 'text':
            for piece in split_long_text(unit[1], MAX_CHARS):
                if state['parts'] and size() + len(piece) > MAX_CHARS:
                    flush(overlap=True)          # 같은 섹션의 긴 글이 넘침 -> 겹쳐서 이어 가기
                add('text', piece)

        elif kind == 'table':
            rows = unit[1]
            table_text = '\n'.join(rows)
            # 지금 카드가 아주 짧으면(예: 표 바로 앞의 '□ 지원내용' 제목 한 줄) 마감하지 않고
            # 표와 같은 카드에 담습니다. 제목만 덩그러니 있는 5자짜리 카드를 막기 위해서입니다.
            keep_with_table = size() < MIN_CHARS
            if len(table_text) <= MAX_CHARS:
                # 표가 지금 카드에 들어가면 같이, 안 들어가면 새 카드에 통째로 넣습니다.
                if state['parts'] and size() + len(table_text) > MAX_CHARS and not keep_with_table:
                    flush()
                add('table', table_text)
            else:
                # 큰 표: 지금 카드를 마감하고, 표를 행 단위로 나눠 각각 카드로 만듭니다.
                if not keep_with_table:
                    flush()
                for piece in split_table(rows, MAX_CHARS):
                    add('table', piece)
                    flush()
    flush()
    return chunks


# ---------------------------------------------------------------------------
# 4. 임베딩용 글(머리표 + 본문) 만들기
# ---------------------------------------------------------------------------
def embed_text_of(title, section_title, content, doc_name=None):
    """임베딩 모델에 넣을 글을 만듭니다.

    예) 공고: 2026년 라이브커머스 지원사업 공고 | 섹션: 2. 지원 자격
        신청일 기준 소상공인 ...
    추가 첨부(신청서 양식, 사업비 지침 등)는 어느 파일인지 알 수 있게 파일 이름을 넣습니다.
    예) 공고: 2026년 뿌리기업 제조로봇 보급사업 | 문서: 3. 사업비 사용 지침서 | 섹션: 인건비
    표 구분선(| --- |), 줄바꿈 표시(<br>), 제목 기호(#)처럼 뜻이 없는 기호는 뺍니다.
    """
    lines = []
    for line in content.split('\n'):
        if TABLE_SEPARATOR.match(line.strip()):
            continue
        line = line.replace('<br>', ' ')
        line = re.sub(r'^#{1,6}\s+', '', line)
        line = re.sub(r'\s+', ' ', line).strip()
        if line:
            lines.append(line)
    # 공고 제목이 이미 '[경북] ...'처럼 대괄호로 시작하는 경우가 많아, 머리표는 대괄호로 감싸지 않습니다.
    # (예전 형식 '[[경북] ... | 섹션]'은 괄호가 두 겹으로 보여 헷갈렸습니다.)
    header = f"공고: {title}"
    if doc_name:
        header += f" | 문서: {doc_name}"
    header += f" | 섹션: {section_title or '본문'}"
    return header + '\n' + '\n'.join(lines)


def sha256(text):
    """글의 지문(64자리)을 만듭니다. 글이 한 글자라도 바뀌면 완전히 다른 값이 나옵니다."""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


# 마스킹이 빠진 게 있는지 넓게 찾아보는 검사용 규칙(가리기 규칙보다 일부러 넓게 잡습니다).
#   예) 063-123-4567, (063) 123-4567, 0502-1234-5678, abc@site.or.kr
LEFTOVER_PHONE = re.compile(r'(?<!\d)0\d{1,3}\)?[-.\s]{0,2}\d{3,4}[-.\s]\d{4}(?!\d)')
LEFTOVER_EMAIL = re.compile(r'(?<![*\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]')


def leftovers(text):
    """가려지지 않고 남은 전화번호·이메일 개수"""
    return len(LEFTOVER_PHONE.findall(text)) + len(LEFTOVER_EMAIL.findall(text))


# ---------------------------------------------------------------------------
# 5. 공고·문서 전체를 카드로 만들기
# ---------------------------------------------------------------------------
def build_all(announcements, documents):
    """DB에서 읽은 공고·문서로 저장할 카드 행 목록을 만듭니다."""
    titles = {a['announcement_id']: a['title'] for a in announcements}
    rows, masked_total = [], 0

    # (1) 변환된 첨부 문서(대표 공고문 + 공유 범위 공고의 추가 첨부)
    for doc in documents:
        # Markdown 변환 도구(docling)는 '&'를 '&amp;', '<'를 '&lt;'처럼 바꿔 적습니다.
        # 그대로 두면 'R&D'와 'R&amp;D'가 다른 글자로 취급되어 검색이 어긋나므로 원래 글자로 되돌립니다.
        # (원본 documents.content_md는 바꾸지 않고, 조각을 만들 때만 되돌립니다.)
        text = html.unescape(doc['content_md'])
        if MASK_PERSONAL:
            masked_md, hits = mask_personal(text)   # 스위치가 켜져 있으면 문서 전체를 가린 뒤 자릅니다.
        else:
            masked_md, hits = text, 0               # 꺼져 있으면(현재) 원문 그대로 자릅니다.
        masked_total += hits
        title = titles[doc['announcement_id']]
        # 대표 공고문(primary)은 공고 제목만으로 충분하고, 추가 첨부만 파일 이름(확장자 뺀 앞 60자)을 붙입니다.
        doc_name = None
        if doc['role'] != 'primary':
            doc_name = re.sub(r'\.[A-Za-z0-9]{2,5}$', '', doc['filename'] or '').strip()[:60] or None
        for seq, c in enumerate(make_chunks(masked_md)):
            embed = embed_text_of(title, c['section_title'], c['content'], doc_name)
            rows.append({
                # 같은 문서·같은 순번이면 항상 같은 번호 -> 다시 실행해도 안정적
                'chunk_id': sha256(f"{doc['document_id']}:attachment:{seq}"),
                'announcement_id': doc['announcement_id'],
                'document_id': doc['document_id'],
                'source_type': 'attachment',
                'seq': seq,
                'section_title': c['section_title'],
                'chunk_type': c['chunk_type'],
                'content': c['content'],
                'embed_text': embed,
                'page_no': c['page_no'],
                'char_len': len(c['content']),
                'content_hash': sha256(embed),
            })

    # (2) API 사업개요: 공고 1,000건 모두 1장씩 (summary_text는 정규화 단계에서 HTML을 글자로 바꾼 값)
    for a in announcements:
        info = []
        if a['category']:
            info.append(f"지원분야: {a['category']}")
        if a['target']:
            info.append(f"지원대상: {a['target']}")
        content = '\n'.join(info + [a['summary_text'] or ''])
        hits = 0
        if MASK_PERSONAL:
            content, hits = mask_personal(content)           # 스위치가 켜져 있을 때만 가림
        masked_total += hits
        embed = embed_text_of(a['title'], '사업개요', content)
        rows.append({
            'chunk_id': sha256(f"{a['announcement_id']}:api_summary:0"),
            'announcement_id': a['announcement_id'],
            'document_id': None,
            'source_type': 'api_summary',
            'seq': 0,
            'section_title': '사업개요',
            'chunk_type': 'text',
            'content': content,
            'embed_text': embed,
            'page_no': None,
            'char_len': len(content),
            'content_hash': sha256(embed),
        })
    return rows, masked_total


def summarize(rows, masked_total):
    """조각 수·길이 분포 등 확인용 숫자를 모읍니다."""
    att = [r for r in rows if r['source_type'] == 'attachment']
    lens = sorted(r['char_len'] for r in att)
    per_doc = Counter(r['document_id'] for r in att)

    def pct(p):
        return lens[min(len(lens) - 1, int(len(lens) * p))] if lens else 0

    return {
        'chunks_total': len(rows),
        'by_source': dict(Counter(r['source_type'] for r in rows)),
        'attachment_by_type': dict(Counter(r['chunk_type'] for r in att)),
        'attachment_documents': len(per_doc),
        'attachment_len': {'min': lens[0] if lens else 0, 'median': statistics.median(lens) if lens else 0,
                           'p90': pct(0.9), 'max': lens[-1] if lens else 0},
        'short_chunks_under_100': sum(1 for x in lens if x < 100),
        'no_section_title': sum(1 for r in att if not r['section_title']),
        'with_page_no': sum(1 for r in att if r['page_no']),
        'chunks_per_document': {'median': statistics.median(per_doc.values()) if per_doc else 0,
                                'top5': [n for _, n in per_doc.most_common(5)]},
        'masked_values': masked_total,
        'leftover_personal': sum(leftovers(r['content']) + leftovers(r['embed_text']) for r in rows),
    }


# ---------------------------------------------------------------------------
# 6. DB 반영
# ---------------------------------------------------------------------------
COLUMNS = ['chunk_id', 'announcement_id', 'document_id', 'source_type', 'seq', 'section_title',
           'chunk_type', 'content', 'embed_text', 'page_no', 'char_len', 'content_hash']


def main():
    import os
    import pymysql
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='DB를 바꾸지 않고 집계만 출력')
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
    try:
        with conn.cursor() as cur:
            # 다른 프로그램이 표를 붙잡고 있으면 무한정 기다리지 않고 30초 뒤 오류로 알려 줍니다.
            # (정규화 때 DB 도구의 열린 트랜잭션 때문에 멈췄던 일을 막기 위한 설정)
            cur.execute('SET SESSION lock_wait_timeout = 30')
            cur.execute('SET SESSION innodb_lock_wait_timeout = 30')

            if not args.dry_run:
                # 표 만들기(이미 있으면 건너뜀). '--'로 시작하는 설명 줄은 빼고 실행합니다.
                ddl = (root / 'schema_v3_chunks.sql').read_text(encoding='utf-8')
                ddl = '\n'.join(l for l in ddl.splitlines() if not l.lstrip().startswith('--'))
                for statement in ddl.split(';'):
                    if statement.strip():
                        cur.execute(statement)

            # 재료 읽기: 공고(제목·사업개요)와 Markdown 변환이 끝난 첨부 문서
            cur.execute('SELECT announcement_id, title, category, target, summary_text, normalized_at '
                        'FROM announcements ORDER BY announcement_id')
            announcements = cur.fetchall()
            if not announcements:
                raise ValueError('announcements가 비어 있습니다. load_bizinfo.py를 먼저 실행하세요.')
            if any(a['normalized_at'] is None for a in announcements):
                raise ValueError('정규화되지 않은 공고가 있습니다. normalize_announcements.py를 먼저 실행하세요.')
            cur.execute('SELECT document_id, announcement_id, role, filename, content_md FROM documents '
                        'WHERE content_md IS NOT NULL AND content_md <> "" ORDER BY document_id')
            documents = cur.fetchall()

            rows, masked_total = build_all(announcements, documents)
            report = summarize(rows, masked_total)
            report['masking'] = 'on' if MASK_PERSONAL else 'off (원문 사용)'
            if MASK_PERSONAL and report['leftover_personal']:
                raise ValueError(f"가려지지 않은 전화번호·이메일 형태가 {report['leftover_personal']}개 있습니다. "
                                 '저장하지 않습니다. 마스킹 규칙을 확인하세요.')

            if not args.dry_run:
                conn.begin()   # 여기부터 끝까지 "전부 성공 아니면 전부 취소"
                cur.execute('SELECT chunk_id, content_hash FROM document_chunks')
                before = {r['chunk_id']: r['content_hash'] for r in cur.fetchall()}

                # 있으면 고치고, 없으면 새로 넣습니다(upsert).
                # 내용이 그대로인 카드는 값이 같아서 사실상 바뀌지 않습니다(updated_at도 그대로).
                sql = (f"INSERT INTO document_chunks ({', '.join(COLUMNS)}) "
                       f"VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
                       'ON DUPLICATE KEY UPDATE ' +
                       ', '.join(f'{c}=VALUES({c})' for c in COLUMNS if c != 'chunk_id'))
                values = [tuple(r[c] for c in COLUMNS) for r in rows]
                for i in range(0, len(values), 300):
                    cur.executemany(sql, values[i:i + 300])

                # 이번에 만들어지지 않은 옛 카드(문서가 짧아져 순번이 줄어든 경우 등)는 지웁니다.
                new_ids = {r['chunk_id'] for r in rows}
                stale = [cid for cid in before if cid not in new_ids]
                for i in range(0, len(stale), 500):
                    part = stale[i:i + 500]
                    cur.execute(f"DELETE FROM document_chunks WHERE chunk_id IN ({', '.join(['%s'] * len(part))})", part)

                # 저장 전 마지막 확인: 카드 수가 맞는지, 카드가 없는 공고가 없는지
                cur.execute('SELECT COUNT(*) AS n FROM document_chunks')
                if cur.fetchone()['n'] != len(rows):
                    raise ValueError('저장된 조각 수가 예상과 다릅니다.')
                cur.execute('SELECT COUNT(*) AS n FROM announcements a WHERE NOT EXISTS '
                            '(SELECT 1 FROM document_chunks c WHERE c.announcement_id = a.announcement_id)')
                if cur.fetchone()['n']:
                    raise ValueError('조각이 하나도 없는 공고가 있습니다.')
                conn.commit()

                report['changes'] = {
                    'new': sum(1 for r in rows if r['chunk_id'] not in before),
                    'changed': sum(1 for r in rows if r['chunk_id'] in before and before[r['chunk_id']] != r['content_hash']),
                    'unchanged': sum(1 for r in rows if before.get(r['chunk_id']) == r['content_hash']),
                    'deleted': len(stale),
                }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    report['mode'] = 'dry-run (DB 변경 없음)' if args.dry_run else 'DB 반영 완료'
    if not args.dry_run:
        # 실행 기록을 data/chunk_runs/<시각>/summary.json에 남깁니다(조치 기록·보고서용).
        out = root / 'data' / 'chunk_runs' / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M%S')
        out.mkdir(parents=True, exist_ok=True)
        (out / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n',
                                          encoding='utf-8')
        report['saved_to'] = str(out)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))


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
        code = getattr(exc, 'args', [''])[0]
        if code == 1205:
            print('다른 프로그램(DB 도구 등)이 표를 붙잡고 있어 30초 기다리다 멈췄습니다. '
                  'DB 도구에서 Commit/Rollback 하거나 연결을 닫은 뒤 다시 실행하세요. DB는 바뀌지 않았습니다.',
                  file=sys.stderr)
        else:
            # DB 오류 메시지에 본문이 섞일 수 있어 종류와 번호만 출력합니다.
            print(f'{type(exc).__name__}: {code}', file=sys.stderr)
        sys.exit(1)
