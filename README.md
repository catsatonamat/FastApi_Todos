# todo-list
a simple todo list app implemented with FastAPI.

## 화면

서버(`http://163.239.77.85:8081`)에 배포한 화면입니다.

| 할 일 목록 | 할 일 수정 |
|:-:|:-:|
| ![할 일 목록: 마감일까지 남은 날을 D-day로 표시](docs/screenshots/01_list.png) | ![할 일 수정: 제목·설명·마감일을 그 자리에서 수정](docs/screenshots/02_edit.png) |
| 마감일까지 남은 날을 D-day(D-0, D-6)로 표시 | 수정을 누르면 그 자리에서 제목·설명·마감일 수정 |
| **수정 저장 후** | **순서 변경과 새 할 일 입력** |
| ![수정 저장 후: 수정한 항목이 목록에 반영](docs/screenshots/03_saved.png) | ![순서 변경: 드래그로 항목 순서를 바꾸고 새 할 일 입력](docs/screenshots/04_reorder.png) |
| 저장하면 바뀐 내용과 D-day(D-1)가 바로 반영 | 드래그로 우선순위를 바꾸고, 오른쪽 폼에 마감일과 함께 새 할 일 입력 |

### Grafana 알림 규칙

`grafana/provisioning/alerting/`의 파일로 만든 알림 규칙 3개(앱 다운, 5xx 오류율, 응답 시간 p95)가 서버 Grafana에 `Provisioned`로 등록되어 정상(Normal) 상태로 동작하는 화면입니다.

![Grafana 알림 규칙: To-Do API 폴더의 규칙 3개가 Provisioned, Normal 상태](docs/screenshots/05_grafana_alerts.png)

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
