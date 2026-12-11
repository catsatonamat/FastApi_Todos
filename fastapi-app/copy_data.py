"""다른 DB의 할 일을 현재 DB(DATABASE_URL)로 옮기는 일회성 스크립트.

v8.0.0까지 쓰던 SQLite 파일(todo.db)의 데이터를 PostgreSQL로 옮길 때 쓴다.
옮길 곳에는 먼저 `alembic upgrade head`로 테이블이 만들어져 있어야 하고, 비어 있어야 한다.
id와 순서(order)는 그대로 유지한다.

사용법:
    python copy_data.py sqlite:////app/data/todo.db
"""
import sys
from pathlib import Path

from sqlalchemy import func, make_url, select

import db
import main


def copy_todos(source_url: str) -> int:
    """source_url DB의 todos를 현재 DB로 옮기고, 옮긴 개수를 반환한다."""
    source_file = make_url(source_url).database if source_url.startswith("sqlite") else None
    if source_file is not None and not Path(source_file).exists():
        # 없는 파일을 열면 SQLite가 빈 파일을 새로 만들어 버리므로 먼저 확인한다
        raise SystemExit(f"{source_file} 파일이 없습니다.")

    with db.get_engine(source_url).connect() as conn:
        items = [main._row_to_dict(r) for r in conn.execute(select(db.todos).order_by(db.todos.c.id))]

    with main._engine().connect() as conn:
        existing = conn.execute(select(func.count()).select_from(db.todos)).scalar_one()
    if existing:
        raise SystemExit(f"옮길 곳에 이미 할 일이 {existing}개 있어 중단합니다. (덮어쓰지 않음)")

    main.save_todos(items)
    return len(items)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(f"{copy_todos(sys.argv[1])}개를 옮겼습니다.")
