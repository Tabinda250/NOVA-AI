"""add conversation memory summary

Revision ID: 0002_conversation_memory
Revises: 0001_initial_schema
Create Date: 2026-12-06 00:10:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_conversation_memory"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("memory_summary", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "memory_summary")
