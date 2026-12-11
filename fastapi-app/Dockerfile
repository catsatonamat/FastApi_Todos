# Python 3.13 slim 베이스 이미지 (3.9는 2025-10 지원 종료, 최신 FastAPI는 Python 3.10 이상 필요)
FROM python:3.13-slim

# .pyc 생성 안 함 / 로그 즉시 출력 / pip 캐시·버전체크 끄기
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# root가 아닌 실행 전용 사용자 생성
# 앱 코드가 있는 /app은 root 소유로 두고, 데이터를 쓰는 /app/data만 appuser 소유로 만든다
RUN useradd --create-home --uid 10001 appuser \
 && mkdir -p /app/data && chown appuser:appuser /app/data

# 작업 디렉토리 설정
WORKDIR /app

# 의존성 먼저 설치 (코드만 바뀌면 이 단계는 캐시 재사용 → 빌드가 빨라짐)
COPY requirements.txt .
RUN pip install -r requirements.txt

# 실행에 필요한 파일만 명시해서 복사 (테스트·보고서·설정 파일이 이미지에 섞여 들어가지 않도록 `COPY . .` 대신 사용)
# --chown 없이 root 소유로 복사해서, 앱이 침해돼도 appuser가 코드를 바꿀 수 없게 한다 (읽기·실행만 가능)
COPY main.py db.py copy_data.py alembic.ini ./
COPY migrations/ ./migrations/
COPY templates/ ./templates/

# 접속할 DB. docker-compose에서는 PostgreSQL 주소로 덮어쓴다.
# compose 없이 이미지만 실행할 때는 appuser가 쓸 수 있는 /app/data의 SQLite 파일을 쓴다.
ENV DATABASE_URL=sqlite:////app/data/todo.db

# 이후 명령은 appuser 권한으로 실행
USER appuser

EXPOSE 8000

# FastAPI 서버 실행
# 시작할 때 Alembic으로 DB 스키마를 최신으로 올린 뒤 서버 실행 (이미 최신이면 아무것도 안 함)
# exec: uvicorn이 셸 대신 PID 1이 되어, docker stop 신호를 바로 받아 정상 종료한다
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000"]