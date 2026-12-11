"""Alembic 실행 환경. `alembic upgrade head` 등을 실행하면 이 파일이 DB에 연결해 마이그레이션을 적용한다."""
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context

import db

config = context.config

# disable_existing_loggers=False: 앱의 액세스 로거(custom.access)를 꺼 버리지 않게 한다
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# `alembic check`, `alembic revision --autogenerate`가 비교할 기준 (db.py의 테이블 정의)
target_metadata = db.metadata

# 접속할 DB: 코드에서 넘긴 값(테스트) → DATABASE_URL 환경변수 → 기본값(로컬 SQLite) 순서
DEFAULT_URL = f"sqlite:///{Path(__file__).resolve().parent.parent / 'todo.db'}"
url = config.attributes.get("database_url") or os.environ.get("DATABASE_URL", DEFAULT_URL)


def run_migrations_offline() -> None:
    """DB에 연결하지 않고 실행할 SQL만 출력한다 (`alembic upgrade head --sql`)."""
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True,
                      render_as_batch=url.startswith("sqlite"))
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = db.get_engine(url)
    with engine.connect() as connection:
        # render_as_batch: SQLite는 ALTER TABLE 기능이 적어서, 컬럼 변경 시 테이블을 새로 만들어 옮기는 방식을 쓴다
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=connection.dialect.name == "sqlite")
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
