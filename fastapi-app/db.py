"""DB 연결과 테이블 정의.

- 어떤 DB를 쓸지는 DATABASE_URL로 정한다.
  예) sqlite:///todo.db, postgresql+psycopg://todo:비밀번호@postgres:5432/todo
- 테이블을 만들거나 바꾸는 일은 Alembic 마이그레이션(migrations/)이 맡는다.
  아래 todos 정의는 코드에서 쿼리를 쓸 때와 `alembic check`로 마이그레이션과 어긋나지 않는지
  비교할 때 쓰며, 이 정의로 테이블을 직접 만들지는 않는다.
"""
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import (
    Boolean, Column, Date, Engine, Index, Integer, MetaData, Table, Text,
    create_engine, event, text,
)
from sqlalchemy.engine import Connection

metadata = MetaData()

# "order"는 SQL 예약어라 컬럼 이름은 sort_order로 두고, API에서는 order로 내보낸다
todos = Table(
    "todos",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("title", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("done", Boolean, nullable=False, server_default=text("false")),
    Column("sort_order", Integer, nullable=False, server_default="0"),
    Column("due_date", Date, nullable=True),
    Index("ix_todos_sort_order", "sort_order"),
    # SQLite: 삭제한 id를 다시 쓰지 않도록 AUTOINCREMENT 사용 (PostgreSQL은 시퀀스라 원래 재사용 안 함)
    sqlite_autoincrement=True,
)

SQLITE_BUSY_TIMEOUT_SECONDS = 5   # 다른 요청이 쓰기 잠금을 잡고 있으면 최대 이만큼 기다린다

_engines: dict[str, Engine] = {}


def get_engine(url: str) -> Engine:
    """URL마다 엔진(연결 풀)을 하나만 만들어 재사용한다."""
    engine = _engines.get(url)
    if engine is None:
        engine = _create_engine(url)
        _engines[url] = engine
    return engine


def _create_engine(url: str) -> Engine:
    if not url.startswith("sqlite"):
        # pool_pre_ping: DB가 재시작돼 끊긴 연결을 쓰기 전에 걸러낸다
        return create_engine(url, pool_pre_ping=True)

    engine = create_engine(url, connect_args={"timeout": SQLITE_BUSY_TIMEOUT_SECONDS})

    # SQLite 드라이버는 트랜잭션을 늦게 시작해, 읽은 뒤 쓰는 사이에 다른 요청이 끼어들 수 있다.
    # 드라이버의 자동 BEGIN을 끄고, 쓰기 트랜잭션은 BEGIN IMMEDIATE로 시작해 잠금을 먼저 잡는다.
    @event.listens_for(engine, "connect")
    def _disable_driver_begin(dbapi_conn, _record):
        dbapi_conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(conn: Connection):
        conn.exec_driver_sql("BEGIN IMMEDIATE" if conn.get_execution_options().get("write") else "BEGIN")

    return engine


@contextmanager
def write_transaction(engine: Engine) -> Generator[Connection]:
    """읽고-고치고-쓰는 작업용 트랜잭션. 시작할 때 쓰기 잠금을 잡아, 동시 요청이 와도
    같은 id·order가 두 번 발급되거나 다른 요청의 변경이 사라지지 않게 한다.
    블록이 끝나면 커밋하고, 예외가 나면 되돌린다."""
    with engine.connect().execution_options(write=True) as conn, conn.begin():
        if engine.dialect.name == "postgresql":
            # 다른 쓰기 트랜잭션만 막고 조회(SELECT)는 막지 않는 잠금. 커밋·롤백 때 풀린다.
            conn.execute(text("LOCK TABLE todos IN SHARE ROW EXCLUSIVE MODE"))
        yield conn


def reset_id_sequence(conn: Connection) -> None:
    """id를 직접 지정해 넣은 뒤, PostgreSQL 시퀀스를 현재 최대 id에 맞춘다.
    (맞추지 않으면 다음 INSERT가 이미 있는 id를 받아 충돌한다. SQLite는 자동으로 맞춰짐)"""
    if conn.dialect.name == "postgresql":
        conn.execute(text(
            "SELECT setval(pg_get_serial_sequence('todos', 'id'), "
            "COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM todos"
        ))
