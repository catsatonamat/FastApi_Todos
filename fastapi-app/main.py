import logging
import os
import sys
import time
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import bindparam, delete, func, insert, select, update
from sqlalchemy.engine import Connection, Engine

import db
from db import todos as todos_table

app = FastAPI(title="To-Do API")

# Prometheus 메트릭 엔드포인트(/metrics). 요청 수·응답 시간 등을 자동으로 수집 (#7)
# 응답 시간 히스토그램 구간(초): 기본값은 0.1/0.5/1뿐이라 1초를 넘는 지연은 모두 "1초"로 계산된다.
# 기존 구간은 그대로 두고(기존 대시보드 쿼리 유지) 긴 구간을 추가해, 알림에 실제 지연 시간이 보이게 한다.
LATENCY_BUCKETS = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)
Instrumentator().instrument(app, latency_lowr_buckets=LATENCY_BUCKETS).expose(
    app, endpoint="/metrics", include_in_schema=False
)

# 액세스 로그를 표준 출력(stdout)으로 기록
# Docker가 stdout을 컨테이너 로그로 저장하고, Alloy가 그 로그를 읽어 Loki로 전송
custom_logger = logging.getLogger("custom.access")
custom_logger.setLevel(logging.INFO)
custom_logger.addHandler(logging.StreamHandler(sys.stdout))
custom_logger.propagate = False                  # 상위 로거로 넘겨 두 번 찍히는 것을 방지

# ← 추가: uvicorn 기본 액세스 로그 끄기 (아래 미들웨어가 대신 기록)
#   켜 두면 요청 1번에 로그가 2줄씩 남아 대시보드 카운트가 2배가 됨
logging.getLogger("uvicorn.access").disabled = True


@app.middleware("http")                          # 모든 요청을 한 줄씩 기록
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    # 처리 중 예외(예: DB 연결 끊김)가 나면 call_next가 응답 대신 예외를 던진다.
    # 그때도 500으로 한 줄 남기고 예외는 그대로 넘긴다 (장애 때 로그가 빠지지 않게)
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        duration = time.perf_counter() - start
        client = request.client.host if request.client else "-"
        # 형식: IP - "METHOD PATH HTTP/1.1" 상태코드 응답시간 → 7번 LogQL 쿼리가 이 형식으로 파싱
        custom_logger.info(
            f'{client} - "{request.method} {request.url.path} HTTP/1.1" '
            f'{status_code} {duration:.3f}s'
        )

BASE_DIR = Path(__file__).resolve().parent
# 접속할 DB는 DATABASE_URL 환경변수로 정한다 (docker-compose에서는 PostgreSQL).
# 없으면 로컬 개발·테스트용으로 이 폴더의 SQLite 파일(todo.db)을 쓴다.
# 테이블은 앱이 만들지 않는다. 실행 전에 `alembic upgrade head`로 만들어 둔다 (컨테이너는 시작할 때 자동 실행).
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'todo.db'}")
TEMPLATES_DIR = BASE_DIR / "templates"

# 입력 제한 (디스크·메모리 소진 방지)
MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2000
MAX_ORDER = 100_000
MAX_TODOS = 1000


# ---------- Pydantic 모델 ----------
class TodoIn(BaseModel):
    """클라이언트가 보내는 입력용 모델 (id 없음). 길이·범위 제한을 건다."""
    # 앞뒤 공백을 제거한 뒤 검사하므로 공백만 있는 제목도 거부된다
    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_LENGTH),
    ]
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    done: bool = False
    order: int = Field(default=0, ge=0, le=MAX_ORDER)
    due_date: date | None = None


class TodoItem(BaseModel):
    """서버가 반환하는 출력용 모델 (id 포함).
    TodoIn을 상속하지 않아, 제한을 두기 전에 저장된 항목도 그대로 조회된다."""
    id: int
    title: str
    description: str = ""
    done: bool = False
    order: int = 0
    due_date: date | None = None


# ---------- DB 저장소 ----------
# 요청은 스레드풀의 여러 스레드에서 동시에 처리된다. 연결은 엔진의 연결 풀에서 요청마다 빌려 쓴다.
# 읽고-고치고-쓰는 엔드포인트는 db.write_transaction() 안에서 쓰기 잠금을 먼저 잡으므로,
# 동시 요청이 와도 같은 id·order가 두 번 발급되거나 다른 요청의 변경이 사라지지 않는다.
# (잠금은 DB에 걸리므로 uvicorn 워커·컨테이너를 여러 개 띄워도 그대로 동작한다)
def _engine() -> Engine:
    return db.get_engine(DATABASE_URL)


def _row_to_dict(row) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "done": bool(row.done),
        "order": row.sort_order,
        "due_date": row.due_date.isoformat() if row.due_date else None,
    }


def _to_values(t: dict) -> dict:
    """dict(또는 model_dump(mode="json") 결과)를 INSERT용 값으로 바꾼다."""
    due = t.get("due_date")
    return {
        "id": t["id"],
        "title": t["title"],
        "description": t.get("description", ""),
        "done": bool(t.get("done", False)),
        "sort_order": t.get("order", 0),
        "due_date": date.fromisoformat(due) if isinstance(due, str) else due,
    }


def _fetch_sorted(conn: Connection) -> list[dict]:
    """우선순위(order) 순으로 전체 항목을 읽는다. order가 같으면 먼저 등록된(id가 작은) 것이 앞."""
    rows = conn.execute(select(todos_table).order_by(todos_table.c.sort_order, todos_table.c.id))
    return [_row_to_dict(r) for r in rows]


def _save_orders(conn: Connection, items: list[dict]) -> None:
    conn.execute(
        update(todos_table).where(todos_table.c.id == bindparam("b_id")).values(sort_order=bindparam("b_order")),
        [{"b_id": t["id"], "b_order": t["order"]} for t in items],
    )


def load_todos() -> list[dict]:
    """전체 항목을 id 순(등록 순)으로 반환한다."""
    with _engine().connect() as conn:
        return [_row_to_dict(r) for r in conn.execute(select(todos_table).order_by(todos_table.c.id))]


def save_todos(todos: list[dict]) -> None:
    """저장된 항목 전체를 주어진 목록으로 바꾼다 (테스트 데이터 준비·데이터 이전에 사용)."""
    with db.write_transaction(_engine()) as conn:
        conn.execute(delete(todos_table))
        if todos:
            conn.execute(insert(todos_table), [_to_values(t) for t in todos])
        db.reset_id_sequence(conn)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="해당 id의 항목을 찾을 수 없습니다.")


# ---------- 엔드포인트 ----------
@app.get("/")
def index():
    """기본 프론트엔드 뷰(HTML) 서빙."""
    return FileResponse(TEMPLATES_DIR / "index.html")


@app.get("/todos", response_model=list[TodoItem])
def read_todos():
    """전체 To-Do 항목 조회 (Read). 우선순위(order) 순으로 정렬한다."""
    with _engine().connect() as conn:
        return _fetch_sorted(conn)


@app.post(
    "/todos",
    response_model=TodoItem,
    status_code=201,
    responses={409: {"description": "항목 수가 상한(MAX_TODOS)에 도달해 더 추가할 수 없음"}},
)
def create_todo(todo: TodoIn):
    """새 To-Do 항목 추가 (Create). 서버가 id와 순서(order)를 부여한다."""
    with db.write_transaction(_engine()) as conn:
        count, max_order = conn.execute(
            select(func.count(), func.coalesce(func.max(todos_table.c.sort_order), -1)).select_from(todos_table)
        ).one()
        if count >= MAX_TODOS:
            raise HTTPException(
                status_code=409,
                detail=f"할 일은 최대 {MAX_TODOS}개까지 저장할 수 있습니다.",
            )
        data = todo.model_dump(exclude={"order"})
        result = conn.execute(insert(todos_table).values(
            title=data["title"], description=data["description"], done=data["done"],
            sort_order=max_order + 1, due_date=data["due_date"],
        ))
        return TodoItem(id=result.inserted_primary_key[0], order=max_order + 1, **data)


@app.put("/todos/{todo_id}", response_model=TodoItem)
def update_todo(todo_id: int, todo: TodoIn):
    """기존 To-Do 항목 수정 (Update)."""
    data = todo.model_dump()
    with db.write_transaction(_engine()) as conn:
        result = conn.execute(
            update(todos_table).where(todos_table.c.id == todo_id).values(
                title=data["title"], description=data["description"], done=data["done"],
                sort_order=data["order"], due_date=data["due_date"],
            )
        )
        if result.rowcount == 0:
            raise _not_found()
    return TodoItem(id=todo_id, **todo.model_dump())


@app.put("/todos/{todo_id}/move", response_model=list[TodoItem])
def move_todo(todo_id: int, direction: Literal["up", "down"]):
    """항목의 우선순위(order)를 이웃 항목과 맞바꾼다. 읽기·수정·쓰기를 한 트랜잭션 안에서
    처리해 동시 요청으로 인한 경쟁 상태(race condition)를 방지한다."""
    with db.write_transaction(_engine()) as conn:
        todos = _fetch_sorted(conn)
        idx = next((i for i, t in enumerate(todos) if t["id"] == todo_id), None)
        if idx is None:
            raise _not_found()

        target_idx = idx - 1 if direction == "up" else idx + 1
        if 0 <= target_idx < len(todos):
            a, b = todos[idx], todos[target_idx]
            a["order"], b["order"] = b["order"], a["order"]
            _save_orders(conn, [a, b])
            todos.sort(key=lambda t: t["order"])

        return todos


@app.put(
    "/todos/{todo_id}/reorder",
    response_model=list[TodoItem],
    responses={404: {"description": "해당 id의 항목이 없음"}},
)
def reorder_todo(todo_id: int, position: Annotated[int, Query(ge=0)]):
    """항목을 목록의 position번째(0부터) 자리로 옮기고 order를 0부터 다시 매긴다.
    position이 목록 길이를 넘으면 맨 끝으로 옮긴다."""
    with db.write_transaction(_engine()) as conn:
        todos = _fetch_sorted(conn)
        idx = next((i for i, t in enumerate(todos) if t["id"] == todo_id), None)
        if idx is None:
            raise _not_found()

        item = todos.pop(idx)
        todos.insert(min(position, len(todos)), item)
        for i, t in enumerate(todos):
            t["order"] = i
        _save_orders(conn, todos)

        return todos


@app.delete("/todos/{todo_id}", status_code=204)
def delete_todo(todo_id: int):
    """To-Do 항목 삭제 (Delete)."""
    with db.write_transaction(_engine()) as conn:
        result = conn.execute(delete(todos_table).where(todos_table.c.id == todo_id))
        if result.rowcount == 0:
            raise _not_found()
    return None
