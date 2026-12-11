"""sort_order 인덱스 추가 (목록 조회가 ORDER BY sort_order로 정렬하므로)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_todos_sort_order", "todos", ["sort_order"])


def downgrade() -> None:
    op.drop_index("ix_todos_sort_order", table_name="todos")
