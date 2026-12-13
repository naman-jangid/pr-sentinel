"""drop customers.legacy_email"""

from alembic import op

revision = "0042"
down_revision = "0041"


def upgrade() -> None:
    op.drop_column("customers", "legacy_email")


def downgrade() -> None:
    raise NotImplementedError("legacy_email data cannot be restored")
