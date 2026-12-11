# todo-list
a simple todo list app implemented with FastAPI.

## 실행 방법 (macOS)

### 1. 프로젝트 폴더로 이동
```bash
cd FastApi_Todos/fastapi-app
```

### 2. 가상환경 생성 및 활성화
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. 의존성 설치
```bash
pip install -r requirements.txt
```

### 4. DB 준비 (Alembic 마이그레이션)
```bash
alembic upgrade head
```
`DATABASE_URL` 환경변수가 없으면 이 폴더의 SQLite 파일(`todo.db`)을 씁니다.
PostgreSQL을 쓰려면 먼저 주소를 지정하세요.
```bash
export DATABASE_URL=postgresql+psycopg://todo:비밀번호@localhost:5432/todo
```

### 5. 서버 실행
```bash
uvicorn main:app --reload
```

### 6. 브라우저에서 접속
```
http://localhost:8000
```

서버를 종료하려면 터미널에서 `Ctrl + C`를 누르세요.
가상환경을 벗어나려면 `deactivate`를 입력하세요.

## Docker Compose로 실행 (PostgreSQL)

```bash
cp .env.example .env          # POSTGRES_PASSWORD를 영문·숫자로 바꾸기
docker compose up -d --build postgres fastapi-app
```
fastapi-app 컨테이너는 시작할 때 `alembic upgrade head`를 먼저 실행해 테이블을 최신으로 맞춥니다.

## 스키마 변경 (Alembic)

```bash
cd fastapi-app
# 1. db.py의 테이블 정의를 고친 뒤 마이그레이션 파일 만들기
alembic revision --autogenerate -m "설명"
# 2. migrations/versions/에 생긴 파일을 확인하고 적용
alembic upgrade head
# 되돌리기 / 현재 버전 / 이력
alembic downgrade -1
alembic current
alembic history
```

## 테스트

```bash
cd fastapi-app
pytest tests                                   # SQLite로 실행
TEST_POSTGRES_URL=postgresql+psycopg://todo:비밀번호@localhost:5432/todo_test pytest tests   # PostgreSQL에서도 실행
```
