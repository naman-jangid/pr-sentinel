"""Risk engine fields: finding signal weight and reach, human verdict override.

Revision ID: b7c1d2e3f4a5
Revises: af46e4232ceb
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: str | None = "af46e4232ceb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VERDICTS = "'LOW_RISK', 'REVIEW_REQUIRED', 'HIGH_RISK', 'BLOCK'"


def upgrade() -> None:
    op.add_column("findings", sa.Column("signal_weight", sa.Float(), nullable=True))
    op.add_column("findings", sa.Column("reach", sa.Float(), nullable=True))
    op.add_column("analyses", sa.Column("human_override", sa.String(length=24), nullable=True))
    op.add_column("analyses", sa.Column("human_override_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_analyses_human_override"),
        "analyses",
        f"human_override IS NULL OR human_override IN ({_VERDICTS})",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_analyses_human_override"), "analyses", type_="check")
    op.drop_column("analyses", "human_override_reason")
    op.drop_column("analyses", "human_override")
    op.drop_column("findings", "reach")
    op.drop_column("findings", "signal_weight")
