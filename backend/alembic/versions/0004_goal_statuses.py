"""goal statuses

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-27 10:26:31.462269

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


NEW = ("active", "paused", "blocked", "completed", "cancelled", "failed")
OLD = ("active", "paused", "completed", "abandoned")
STATUS = postgresql.ENUM(*NEW, name="goal_status", create_type=False)


def _retype(values: tuple[str, ...], mapping: str) -> None:
    """Postgres can't drop an enum value: rebuild the type and map the column's rows."""
    op.execute("ALTER TABLE goals ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE goal_status RENAME TO goal_status_old")
    op.execute(f"CREATE TYPE goal_status AS ENUM ({', '.join(repr(v) for v in values)})")
    op.execute(
        "ALTER TABLE goals ALTER COLUMN status TYPE goal_status "
        f"USING ({mapping})::goal_status"
    )
    op.execute("ALTER TABLE goals ALTER COLUMN status SET DEFAULT 'active'")
    op.execute("DROP TYPE goal_status_old")


def upgrade() -> None:
    """Six statuses (abandoned goals become cancelled), status reasons and history."""
    _retype(NEW, "CASE status::text WHEN 'abandoned' THEN 'cancelled' ELSE status::text END")
    op.create_table(
        "goal_status_changes",
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", STATUS, nullable=False),
        sa.Column("to_status", STATUS, nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("automatic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["goal_id"], ["goals.id"], name=op.f("fk_goal_status_changes_goal_id_goals"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_goal_status_changes_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goal_status_changes")),
    )
    op.create_index(op.f("ix_goal_status_changes_goal_id"), "goal_status_changes", ["goal_id"], unique=False)
    op.create_index(op.f("ix_goal_status_changes_user_id"), "goal_status_changes", ["user_id"], unique=False)
    op.add_column("goals", sa.Column("status_note", sa.String(length=500), nullable=True))
    op.add_column("goals", sa.Column("blocked_by_links", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("goals", sa.Column("resume_status", STATUS, nullable=True))


def downgrade() -> None:
    """Back to four statuses: blocked goals become active, cancelled and failed abandoned."""
    op.drop_column("goals", "resume_status")
    op.drop_column("goals", "blocked_by_links")
    op.drop_column("goals", "status_note")
    op.drop_index(op.f("ix_goal_status_changes_user_id"), table_name="goal_status_changes")
    op.drop_index(op.f("ix_goal_status_changes_goal_id"), table_name="goal_status_changes")
    op.drop_table("goal_status_changes")
    _retype(
        OLD,
        "CASE status::text WHEN 'blocked' THEN 'active' WHEN 'cancelled' THEN 'abandoned' "
        "WHEN 'failed' THEN 'abandoned' ELSE status::text END",
    )
