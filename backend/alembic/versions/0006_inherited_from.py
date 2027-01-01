"""goals.cancelled_with becomes goals.inherited_from (every status passes down), plus resume_note

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-27

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(old: str, new: str) -> None:
    op.alter_column("goals", old, new_column_name=new)
    op.execute(f"ALTER INDEX ix_goals_{old} RENAME TO ix_goals_{new}")
    op.execute(f"ALTER TABLE goals RENAME CONSTRAINT fk_goals_{old}_goals TO fk_goals_{new}_goals")


def upgrade() -> None:
    _rename("cancelled_with", "inherited_from")
    op.add_column("goals", sa.Column("resume_note", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("goals", "resume_note")
    _rename("inherited_from", "cancelled_with")
