"""LitePerm 初始模式。"""

import sqlalchemy as sa
from alembic import op

revision = "ed48b9022b1a"
down_revision = None
branch_labels = ("nonebot_plugin_liteperm",)
depends_on = None


def upgrade(name: str = "") -> None:
    if name:
        return
    op.create_table(
        "liteperm_member",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("raw_id", sa.String(32), nullable=False),
        sa.Column("permissions", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.UniqueConstraint(
            "platform", "kind", "raw_id", name="uq_liteperm_member_identity"
        ),
    )
    op.create_table(
        "liteperm_group",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("permissions", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
    )
    op.create_table(
        "liteperm_membership",
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("liteperm_member.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "group_id",
            sa.Integer,
            sa.ForeignKey("liteperm_group.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index(
        "ix_liteperm_membership_group_id", "liteperm_membership", ["group_id"]
    )
    op.create_table(
        "liteperm_import",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("digest", sa.String(128), nullable=False),
    )


def downgrade(name: str = "") -> None:
    if name:
        return
    for table in (
        "liteperm_import",
        "liteperm_membership",
        "liteperm_group",
        "liteperm_member",
    ):
        op.drop_table(table)
