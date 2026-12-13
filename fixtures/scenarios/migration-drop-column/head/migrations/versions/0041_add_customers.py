"""add customers"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("legacy_email", sa.String(320)),
    )


def downgrade() -> None:
    op.drop_table("customers")
