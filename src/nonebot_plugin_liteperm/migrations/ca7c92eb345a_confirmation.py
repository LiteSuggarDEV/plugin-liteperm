"""跨进程保存待确认的管理操作。"""

import sqlalchemy as sa
from alembic import op

revision = "ca7c92eb345a"
down_revision = "ed48b9022b1a"
branch_labels = None
depends_on = None


def upgrade(name: str = "") -> None:
    if name:
        return
    op.create_table(
        "liteperm_confirmation",
        sa.Column("actor", sa.String(128), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("expires", sa.Integer, nullable=False),
    )


def downgrade(name: str = "") -> None:
    if not name:
        op.drop_table("liteperm_confirmation")
