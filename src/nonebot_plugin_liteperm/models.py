"""权限主体、复用组、成员关系与一次性导入凭证。"""

from typing import Any, ClassVar

from nonebot_plugin_orm import Model
from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class Member(Model):
    __tablename__ = "liteperm_member"
    __table_args__ = (
        UniqueConstraint(
            "platform", "kind", "raw_id", name="uq_liteperm_member_identity"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16))
    raw_id: Mapped[str] = mapped_column(String(32))
    permissions: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__: ClassVar[dict[str, Any]] = {"version_id_col": version}


class PermissionGroup(Model):
    __tablename__ = "liteperm_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    permissions: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__: ClassVar[dict[str, Any]] = {"version_id_col": version}


class Membership(Model):
    __tablename__ = "liteperm_membership"
    member_id: Mapped[int] = mapped_column(
        ForeignKey("liteperm_member.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("liteperm_group.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class ImportRecord(Model):
    __tablename__ = "liteperm_import"
    id: Mapped[int] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(128))


class PendingConfirmation(Model):
    """每位操作者仅保留最近一次预览，供不同进程核对。"""

    __tablename__ = "liteperm_confirmation"
    actor: Mapped[str] = mapped_column(String(128), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    expires: Mapped[int] = mapped_column()
