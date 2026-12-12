"""Finding risk_group_ids hold display ids ("RG1"), not UUIDs.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "findings",
        "risk_group_ids",
        type_=postgresql.ARRAY(sa.String(length=16)),
        postgresql_using="risk_group_ids::varchar(16)[]",
    )


def downgrade() -> None:
    op.execute("UPDATE findings SET risk_group_ids = '{}'")
    op.alter_column(
        "findings",
        "risk_group_ids",
        type_=postgresql.ARRAY(sa.UUID()),
        postgresql_using="risk_group_ids::uuid[]",
    )
