# 게임 팀원 모집 서비스

게임 프로젝트를 함께 만들 팀원을 모집하고, 지원자를 검토·관리하는 웹서비스입니다.

## 작성자 및 배포 정보

- 학번 / 이름: [202212082] / [고세윤]
- 서비스명: 게임 팀원 모집

## 주요 기능

- 회원가입 및 로그인
- 모집글 등록·조회·수정·삭제
- 모집 인원과 모집 상태 관리
- 모집글 지원 및 지원 내역 조회
- 모집자의 지원 승인·거절 및 모집 마감
- 지원자의 본인 대기 지원 취소
- 정원 도달 시 모집 자동 마감 및 남은 대기 지원 거절

## 사용 기술

| 구분 | 기술 |
|---|---|
| 프론트엔드 | React, Vite |
| 백엔드 | Python, FastAPI, Uvicorn |
| 데이터베이스 | SQLite |
| 인증 | JWT, PyJWT |

- Node.js: 20.19 이상
- Python: 3.10 이상
- Python·Node 패키지 버전: `backend-fastapi/requirements.txt`, `frontend-react/package.json` 참조

### 로컬 실행

1. `backend-fastapi` 폴더에서 가상환경을 만들고 패키지를 설치합니다.
2. `.env.example`을 `.env`로 복사합니다.
3. `.env`의 `JWT_SECRET` 자리표시자를 실제 키로 바꿉니다.
4. `.env` 파일을 저장소에 커밋하지 않습니다.

JWT 키는 다음 명령으로 생성할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

생성된 64자리 16진수 값을 `.env`의 `JWT_SECRET`에 입력합니다. `.env.example`의 자리표시자 값은 실행용 키가 아니므로 그대로 두면 백엔드가 시작되지 않습니다.

주요 환경 변수:

| 변수 | 기본값 | 설명 |
|---|---|---|
| `JWT_SECRET` | `.env`에 직접 설정 | JWT 서명 키 |
| `JWT_ISSUER` | `webservice-class` | 토큰 발급자 |
| `JWT_AUDIENCE` | `board-api` | 토큰 대상 |
| `TOKEN_TTL` | `180` | 토큰 유효 시간(초) |
| `DB_FILE` | `data/board.sqlite` | SQLite 파일 경로 |

## 로컬 실행 방법

### 1. 백엔드 설치 및 실행

저장소의 `backend-fastapi` 폴더에서 실행합니다.

```powershell
cd backend-fastapi
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`의 `JWT_SECRET`을 생성한 값으로 교체한 다음 백엔드를 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

정상 실행 확인 주소:

```text
http://127.0.0.1:8000/api/health
```

### 2. 프론트엔드 설치 및 실행

새 PowerShell 창에서 `frontend-react` 폴더로 이동합니다.

```powershell
cd frontend-react
npm ci
npm run build
npm run preview
```

브라우저에서 다음 주소를 엽니다.

```text
http://127.0.0.1:4173
```

개발 모드로 실행할 때는 아래 명령을 사용합니다.

```powershell
npm run dev
```

## 데이터베이스 및 예시 계정

SQLite 데이터베이스는 기본 설정에서 `backend-fastapi/data/board.sqlite`에 저장됩니다. 필요한 테이블은 서버 시작 시 생성됩니다.

| 사용자 | 이메일 | 비밀번호 | 용도 |
|---|---|---|---|
| Alice | `alice@class.test` | `Classroom!2026` | 기본 모집자 예시 |
| Bob | `bob@class.test` | `Classroom!2026` | 기본 지원자 예시 |

필요한 경우 회원가입하여 사용합니다.

## 데이터베이스 초기화
README의 **데이터베이스 초기화** 부분에 아래 내용을 넣으면 돼.

### 데이터베이스 초기화

계정·모집글·지원 내역 데이터를 삭제합니다. 초기화 전에 백엔드 서버를 `Ctrl+C`로 종료한 뒤, PowerShell에서 `backend-fastapi` 폴더로 이동해 실행합니다.

```powershell
@'
from dotenv import load_dotenv
load_dotenv(dotenv_path=".env")

import os
import sqlite3

db_path = os.getenv("DB_FILE", "data/board.sqlite")
db = sqlite3.connect(db_path)
db.execute("PRAGMA foreign_keys = ON")

tables = {
    row[0]
    for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )
}

for table in ("applications", "recruitments", "posts", "users"):
    if table in tables:
        db.execute(f"DELETE FROM {table}")

if "sqlite_sequence" in tables:
    db.execute(
        "DELETE FROM sqlite_sequence "
        "WHERE name IN ('applications', 'recruitments', 'posts', 'users')"
    )

db.commit()
db.close()
print("테이블 구조는 유지하고 DB 데이터를 초기화했습니다.")
'@ | .\.venv\Scripts\python.exe -
```
## 주요 업무 규칙

- 로그인한 사용자만 모집 중인 글에 지원할 수 있습니다.
- 모집자는 본인 모집글에 지원할 수 없습니다.
- 같은 사용자는 같은 모집글에 한 번만 지원할 수 있습니다.
- 지원 취소 기록은 유지하며 취소 후 재지원은 허용하지 않습니다.
- 모집자만 지원자를 승인·거절하거나 모집글을 마감할 수 있습니다.
- 지원자는 본인의 `PENDING` 상태 지원만 취소할 수 있습니다.
- 승인 인원이 정원에 도달하면 모집글을 자동 마감하고 남은 대기 지원을 거절합니다.
- 모집자가 직접 마감할 때도 남은 대기 지원을 거절합니다.
- 승인·마감과 연결된 상태 변경은 트랜잭션으로 처리합니다.

## 주요 API

| 메서드 | 경로 | 기능 |
|---|---|---|
| `POST` | `/api/auth/register` | 회원가입 |
| `POST` | `/api/auth/login` | 로그인 및 JWT 발급 |
| `GET` | `/api/posts` | 모집글 목록 조회 |
| `POST` | `/api/posts` | 모집글 등록 |
| `GET` | `/api/posts/{id}` | 모집글 상세 조회 |
| `PUT` | `/api/posts/{id}` | 모집글 제목·소개 수정 |
| `DELETE` | `/api/posts/{id}` | 모집글 삭제 |
| `POST` | `/api/posts/{id}/applications` | 모집글 지원 |
| `GET` | `/api/posts/{id}/applications` | 모집자의 지원자 목록 조회 |
| `GET` | `/api/applications/mine` | 본인 지원 목록 조회 |
| `POST` | `/api/applications/{id}/decision` | 지원 승인 또는 거절 |
| `POST` | `/api/applications/{id}/cancel` | 본인 지원 취소 |
| `POST` | `/api/posts/{id}/close` | 모집글 마감 |

## 자동화 테스트

`backend-fastapi` 폴더에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
