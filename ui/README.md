# 지원사업 찾기 도우미 – 화면(UI)

지원사업 공고 RAG 프로젝트의 사용자 화면입니다. Python **Streamlit**으로 만들었습니다.
지금은 **가짜 데이터(mock)**로 동작하며, 서버(FastAPI)가 준비되면 설정값 하나만 바꿔 연결합니다.

| 화면 | 파일 | 내용 |
|---|---|---|
| C1 검색 홈 | `user_page.py` | 회사 조건 선택, 질문 입력, 예시 질문, 마감 임박·새 공고, 답변 방식 안내 |
| C2 결과·답변 | `user_page.py` | 왼쪽 답변(근거 답변 / 숫자 답변 / 답 없음 / 오류), 오른쪽 관련 공고 목록 |
| C3 공고 상세 | `user_page.py` | 공고 정보, 근거 문단 강조, 원문 링크 |
| C4 데이터 갱신 | `admin_page.py` | 현재 상태, 갱신 버튼과 진행 단계, 결과, 이력 |

---

## 1. 처음 한 번만: 준비

### 1-1. Python 3.11 설치 (Cursor 밖, Windows에 설치)
1. https://www.python.org/downloads/release/python-3119/ 에서 **Windows installer (64-bit)** 를 내려받아 실행합니다.
2. 첫 화면 아래쪽 **"Add python.exe to PATH"를 반드시 체크**하고 `Install Now`를 누릅니다.
3. Windows 검색창에 `cmd` → 명령 프롬프트에서 `python --version` 입력 → `Python 3.11.9`가 나오면 성공.

### 1-2. Cursor(또는 VS Code)에서 폴더 열기
1. 이 폴더(`support_ui`)를 원하는 곳에 압축 해제합니다. 예: `C:\Projects\support_ui`
2. Cursor 실행 → `File` → `Open Folder` → `support_ui` 폴더 선택
3. 왼쪽 확장 프로그램(`Ctrl + Shift + X`)에서 **Python** 검색 → 설치

### 1-3. 가상환경 만들고 필요한 프로그램 설치
Cursor 메뉴 `Terminal` → `New Terminal` (또는 `` Ctrl + ` ``) 을 열고 아래를 **한 줄씩** 입력합니다.

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

- 두 번째 줄 후 프롬프트 앞에 `(venv)` 가 보이면 정상입니다.
- 두 번째 줄에서 **"스크립트를 실행할 수 없습니다"** 오류가 나면, 아래를 한 번 입력하고 다시 두 번째 줄을 입력하세요.
  ```
  Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
  ```

## 2. 실행하기 (매번)

터미널에서:

```
venv\Scripts\activate
streamlit run app.py
```

브라우저가 자동으로 열리고 `http://localhost:8501` 에 화면이 나옵니다.
끝낼 때는 터미널에서 `Ctrl + C`.

> 코드를 고친 뒤 화면에 반영이 안 되면: 브라우저 오른쪽 위 메뉴의 `Rerun`, 그래도 안 되면 터미널에서 `Ctrl + C` 후 다시 `streamlit run app.py`.

## 3. 시연(데모)용으로 눌러 볼 것

| 해 볼 것 | 보이는 화면 |
|---|---|
| 예시 질문 "온라인 판매에 도움 되는 지원사업 있어?" | 공고 근거 답변 + 출처 [1][2] |
| 출처 옆 `원문 보기` | 오른쪽에 공고 상세, 근거 문단 노란색 강조 |
| "이번 달 마감되는 공고 몇 건이야?" | 숫자 답변 (DB에서 직접 센 값) |
| "내년에 어떤 지원사업이 나올지 예측해줘" | 근거 없음 안내 |
| 아래 입력창에 `오류테스트` | 오류 안내 + 다시 시도 |
| 지역을 `부산`으로 바꾸고 "라이브커머스 지원 있어?" | 조건에 맞는 공고 없음 → 지역 조건 빼고 다시 찾기 |
| 첫 화면 공고 카드의 `이 공고 보기` | 공고 둘러보기 + 추천 질문 |
| 위쪽 `운영자: 데이터 갱신` → 갱신 버튼 | 4단계 진행, 신규·변경·마감·실패 건수, 이력 |

## 4. 서버(FastAPI)와 연결하기

`api_client.py` 맨 위의 설정만 바꿉니다.

```python
USE_MOCK = False                      # True → False
BASE_URL = "http://localhost:8000"    # 서버 담당에게 받은 주소
```

서버가 돌려줘야 하는 응답 형식은 `api_client.py`의 `ask()` 설명과 `mock_data.py`의 `mock_ask()`를 기준으로 서버 담당과 맞춥니다.

| API | 쓰는 화면 |
|---|---|
| `POST /api/ask` | C1, C2 (질문 → 답변) |
| `GET /api/notices/{notice_id}` | C3 (공고 상세) |
| `GET /api/notices?kind=soon|new` | C1 (마감 임박·새 공고) |
| `POST /api/admin/refresh`, `GET /api/admin/refresh-log`, `GET /api/admin/stats` | C4 |

## 5. 파일 구조

```
support_ui/
├─ app.py            프로그램 시작 파일 (사용자/운영자 메뉴)
├─ user_page.py      사용자 화면 C1·C2·C3
├─ admin_page.py     운영자 화면 C4
├─ api_client.py     서버와 통신하는 창구 (USE_MOCK 설정)
├─ mock_data.py      가짜 공고 데이터와 가짜 서버 응답
├─ ui_parts.py       공통 디자인(CSS)과 배지 같은 화면 조각
├─ requirements.txt  설치할 프로그램 목록
└─ .streamlit/config.toml  화면 색상 설정
```

## 6. 코드 출처

- 직접 작성 (화면 설계서 기준, AI 도구의 도움을 받아 작성)
- 사용 오픈소스: Streamlit, requests, pandas
- 공고 데이터는 화면 시안용 가상 데이터입니다. 실제 데이터는 기업마당 API로 수집합니다.
