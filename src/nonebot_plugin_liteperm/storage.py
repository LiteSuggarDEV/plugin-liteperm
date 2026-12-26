"""每次操作使用独立 ORM 事务，不在查询时创建主体。"""

from asyncio import sleep
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from nonebot_plugin_orm import get_session
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from .identity import Subject
from .models import ImportRecord, Member, Membership, PermissionGroup

if TYPE_CHECKING:
    from .legacy import LegacyBatch

DEFAULTS = ("default", "default_group")


def _enable_foreign_keys(connection: Any, *_: Any) -> None:
    # ORM 迁移可能已创建池连接，checkout 同时覆盖已有和新连接。
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


@asynccontextmanager
async def transaction(*, write: bool = False) -> AsyncIterator[AsyncSession]:
    async with get_session() as db:
        engine = db.get_bind(mapper=Member)
        if engine.dialect.name == "sqlite" and not event.contains(
            engine, "checkout", _enable_foreign_keys
        ):
            event.listen(engine, "checkout", _enable_foreign_keys)
        async with db.begin():
            conn = await db.connection(bind_arguments={"mapper": Member})
            if conn.dialect.name == "sqlite":
                if not (await conn.exec_driver_sql("PRAGMA foreign_keys")).scalar():
                    raise RuntimeError("SQLite 外键未启用")
                if write:
                    raw = await conn.get_raw_connection()
                    if raw.driver_connection is None:
                        raise RuntimeError("SQLite 连接已关闭")
                    if not raw.driver_connection.in_transaction:
                        await conn.exec_driver_sql("BEGIN IMMEDIATE")
            yield db


async def member(db: AsyncSession, key: Subject) -> Member | None:
    return await db.scalar(
        select(Member).filter_by(
            platform=key.platform, kind=key.kind, raw_id=key.raw_id
        )
    )


async def group(db: AsyncSession, name: str) -> PermissionGroup | None:
    return await db.scalar(
        select(PermissionGroup).filter_by(name=name).with_for_update()
    )


async def load(key: Subject) -> tuple[dict[str, bool], dict[str, dict[str, bool]]]:
    async with transaction() as db:
        row = await member(db, key)
        linked = (
            select(Membership.group_id).where(Membership.member_id == row.id)
            if row
            else None
        )
        condition = PermissionGroup.name == key.default_group
        if linked is not None:
            condition = condition | PermissionGroup.id.in_(linked)
        groups = await db.scalars(
            select(PermissionGroup).where(condition).order_by(PermissionGroup.name)
        )
        return (
            dict(row.permissions) if row else {},
            {g.name: dict(g.permissions) for g in groups},
        )


async def initialize(batch: "LegacyBatch | None", approved: str) -> None:
    attempt = 0
    while True:
        attempt += 1
        try:
            await _initialize(batch, approved)
            return
        except (IntegrityError, OperationalError) as exc:
            if attempt == 3 or (
                isinstance(exc, OperationalError)
                and "database is locked" not in str(exc.orig).lower()
            ):
                raise
            await sleep(0.05 * attempt)


async def _initialize(batch: "LegacyBatch | None", approved: str) -> None:
    async with transaction(write=True) as db:
        record = await db.get(ImportRecord, 1)
        if batch and record and record.digest != batch.digest:
            raise ValueError("旧数据与已导入批次不同，请核对并移出旧目录，禁止自动覆盖")
        if batch and not record:
            if approved != batch.digest:
                raise ValueError(
                    f'请先备份并审核旧数据，再在 config.toml 设置 import_digest = "{batch.digest}"'
                )
            # 先争用唯一批次记录，另一个进程提交后由外层重开事务校验摘要。
            db.add(ImportRecord(id=1, digest=batch.digest))
            await db.flush()
            if (
                await db.scalar(select(Member.id).limit(1)) is not None
                or await db.scalar(select(PermissionGroup.id).limit(1)) is not None
            ):
                raise ValueError("非空数据库禁止导入，需先核对目标库")
            groups = {
                name: PermissionGroup(name=name, permissions=nodes)
                for name, nodes in batch.groups.items()
            }
            members = {
                key: Member(
                    platform="qq", kind=key[0], raw_id=key[1], permissions=nodes
                )
                for key, nodes in batch.members.items()
            }
            db.add_all([*groups.values(), *members.values()])
            await db.flush()
            for kind, raw, name in batch.memberships:
                db.add(
                    Membership(
                        member_id=members[kind, raw].id, group_id=groups[name].id
                    )
                )
            await db.flush()
            imported_members = {
                (kind, raw): nodes
                for kind, raw, nodes in (
                    await db.execute(
                        select(Member.kind, Member.raw_id, Member.permissions)
                    )
                ).tuples()
            }
            imported_groups = dict(
                (
                    await db.execute(
                        select(PermissionGroup.name, PermissionGroup.permissions)
                    )
                )
                .tuples()
                .all()
            )
            if imported_members != batch.members or imported_groups != batch.groups:
                raise ValueError("导入后节点校验失败")
            actual = set(
                (
                    await db.execute(select(Membership.member_id, Membership.group_id))
                ).tuples()
            )
            if actual != {
                (members[k, r].id, groups[g].id) for k, r, g in batch.memberships
            }:
                raise ValueError("权限组关系校验失败")
        for name in DEFAULTS:
            if await group(db, name) is None:
                db.add(PermissionGroup(name=name, permissions={}))
