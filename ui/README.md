# 지원사업 찾기 도우미 – 화면(UI)

지원사업 공고 RAG 프로젝트의 사용자 화면입니다. Python **Streamlit**으로 만들었습니다.
그냥 실행하면 **가짜 데이터(mock)**로 동작하고, 환경 변수 `USE_MOCK=false`를 주면 실제 서버(FastAPI)에 연결합니다.

| 화면 | 파일 | 내용 |
|---|---|---|
| 결과·답변 | `user_page.py` | 질문, 근거 답변 / 근거 없음, 출처, 오른쪽 관련 공고 |
| 공고 상세 | `user_page.py` | 오른쪽 패널. 근거 문단 강조, 데이터 계보, 원문 링크 |

MVP에서는 회사 조건 선택, 운영자 화면, 공고 둘러보기, 숫자 답변을 빼 두었습니다. 회사 조건은 질문 문장에 적습니다.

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
| "업력 2년, 연 매출 5억인데 신청할 수 있는 사업 있어?" | 공고 근거 답변 + 출처 [1][2] + 오른쪽 관련 공고 |
| 출처 옆 `원문 보기` | 오른쪽 공고 상세, 근거 문단 노란색 |
| 상세 안의 `데이터 계보 펼치기` | 답변 → 공고 → 검색용 문단(Qdrant) → 원래 표(RDB) |
| 아래 입력창에 "제출 서류는 뭐야?" | 직전 공고를 이어서 서류 근거 답변 |
| "내년 공고 예측해줘" | 근거 없음. 공고에 없는 내용은 만들지 않음 |

## 4. 서버(FastAPI)와 연결하기

코드는 고치지 않고 환경 변수로 바꿉니다. 저장소 루트의 `docker compose up -d`로 띄우면 이미 실제 서버에 연결되어 있습니다.

| 환경 변수 | 기본값 | 뜻 |
|---|---|---|
| `USE_MOCK` | `true` | `false`면 실제 서버에 연결 |
| `BASE_URL` | `http://localhost:8000` | 서버 주소 |

Windows 명령 프롬프트:

```
set USE_MOCK=false
streamlit run app.py
```

Mac:

```
USE_MOCK=false streamlit run app.py
```

응답 형식은 서버를 띄운 뒤 `http://localhost:8000/docs`에서 확인합니다.

| API | 쓰는 화면 |
|---|---|
| `POST /api/ask` | 질문 → 답변. 입력은 질문과 session_id. 회사 조건 필드는 없음 |
| `GET /api/notices/{announcement_id}?chunk_ids=` | 공고 상세. 근거 문단과 앞뒤만 |
| `GET /api/lineage/{chunk_id}` | 데이터 계보 |

숫자 답변(sql), 운영자 갱신, 데이터 기준 시각 API는 MVP 화면에서 빼 두었습니다.

## 5. 파일 구조

```
support_ui/
├─ app.py            프로그램 시작 파일 (결과 화면만 실행)
├─ user_page.py      질문·답변·공고 상세·데이터 계보
├─ admin_page.py     이전 운영자 화면. MVP 메뉴에서는 빼 둠
├─ api_client.py     서버와 통신하는 창구 (USE_MOCK, BASE_URL)
├─ mock_data.py      가짜 공고 데이터와 가짜 서버 응답
├─ ui_parts.py       공통 디자인(CSS)과 배지 같은 화면 조각
├─ tests/            화면 동작 테스트
├─ requirements.txt  설치할 프로그램 목록
└─ .streamlit/config.toml  화면 색상 설정
```

## 6. 코드 출처

- 직접 작성 (화면 설계서 기준, AI 도구의 도움을 받아 작성)
- 사용 오픈소스: Streamlit, requests, pandas
- 공고 데이터는 화면 시안용 가상 데이터입니다. 실제 데이터는 기업마당 API로 수집합니다.
