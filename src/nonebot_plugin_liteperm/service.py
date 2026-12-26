"""统一事件鉴权和管理操作，写入期间隔离事件缓存。"""

import hashlib
import json
from asyncio import Lock
from dataclasses import dataclass, field
from time import time

from nonebot.adapters import Event
from nonebot.message import event_postprocessor, event_preprocessor
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from . import storage
from .config import data_manager
from .identity import Subject
from .models import Member, Membership, PendingConfirmation, PermissionGroup
from .nodelib import Permissions, validate_node


@dataclass(frozen=True)
class Snapshot:
    own: Permissions
    groups: tuple[tuple[str, Permissions], ...]

    def source(self, node: str) -> str | None:
        if self.own.check_permission(node):
            return "直接权限"
        return next(
            (
                f"权限组 {name}"
                for name, nodes in self.groups
                if nodes.check_permission(node)
            ),
            None,
        )


@dataclass
class EventCache:
    snapshots: dict[Subject, Snapshot] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)


_events: dict[int, EventCache] = {}


@event_preprocessor
async def begin_event(event: Event) -> None:
    if data_manager.config.event_cache:
        _events[id(event)] = EventCache()


@event_postprocessor
async def end_event(event: Event) -> None:
    _events.pop(id(event), None)


def group_name(raw: str) -> str:
    if not raw or len(raw) > 255 or any(c.isspace() for c in raw):
        raise ValueError("权限组名应为 1 至 255 个非空白字符")
    return raw


def edit_nodes(nodes: Permissions, op: str, target: str, value: str) -> None:
    node = validate_node(target)
    if op == "set" and value.lower() in ("true", "false"):
        nodes.set_permission(node, value.lower() == "true")
    elif op == "del":
        nodes.del_permission(node)
    elif op == "unset":
        nodes.unset(node)
    else:
        raise ValueError("不支持的操作或布尔值，set 需要 true/false")


async def confirm_operation(
    db: AsyncSession, actor: str, confirmed: bool, state: tuple[object, ...]
) -> bool:
    if not actor or len(actor) > 128:
        raise ValueError("需要有效的操作者 ID")
    fingerprint = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    pending = await db.get(PendingConfirmation, actor, with_for_update=True)
    now = int(time())
    if confirmed:
        if not pending or pending.expires <= now or pending.fingerprint != fingerprint:
            raise ValueError("预览不存在、已过期或数据已改变，请重新预览")
        await db.delete(pending)
        return True
    if pending is None:
        pending = PendingConfirmation(actor=actor)
        db.add(pending)
    pending.fingerprint = fingerprint
    pending.expires = now + 120
    return False


async def copy_nodes(
    db: AsyncSession, nodes: Permissions, op: str, target: str
) -> tuple[Permissions, PermissionGroup]:
    source = await storage.group(db, group_name(target))
    if source is None:
        raise ValueError("来源权限组不存在")
    if op == "set":
        return Permissions(dict(source.permissions)), source
    if op not in ("add", "del"):
        raise ValueError("parent 只支持 add/set/del")
    existing = nodes.to_flat()
    for name, state in source.permissions.items():
        if op == "del":
            nodes.unset(name)
        elif name not in existing:
            nodes.set_permission(name, state)
    return nodes, source


async def link(db: AsyncSession, row: Member, op: str, target: str) -> str:
    if target in storage.DEFAULTS:
        raise ValueError("默认权限组由系统自动关联")
    group = await storage.group(db, group_name(target))
    if group is None:
        raise ValueError("权限组不存在")
    await db.flush()
    relation = await db.get(Membership, (row.id, group.id))
    if op == "add" and not relation:
        db.add(Membership(member_id=row.id, group_id=group.id))
        return f"已加入权限组 {target}"
    if op == "del" and relation:
        await db.delete(relation)
        return f"已退出权限组 {target}"
    raise ValueError("已在权限组中" if op == "add" else "未加入该权限组或操作无效")


class PermissionService:
    def __init__(self) -> None:
        self._generation = 0
        self._writes = Lock()

    async def _load(self, key: Subject) -> Snapshot:
        own, groups = await storage.load(key)
        return Snapshot(
            Permissions(own),
            tuple((name, Permissions(data)) for name, data in groups.items()),
        )

    async def _snapshot(self, key: Subject, event: Event | None = None) -> Snapshot:
        cache = _events.get(id(event)) if event is not None else None
        if cache is None:
            return await self._load(key)
        async with cache.lock:
            while True:
                async with self._writes:
                    if key in cache.snapshots:
                        return cache.snapshots[key]
                    generation = self._generation
                result = await self._load(key)
                if generation == self._generation:
                    cache.snapshots[key] = result

    async def snapshot(self, key: Subject, event: Event | None = None) -> Snapshot:
        """外部调用只得到副本，不能改写本事件中后续鉴权使用的节点。"""
        view = await self._snapshot(key, event)
        return Snapshot(
            Permissions(view.own.to_flat()),
            tuple((name, Permissions(nodes.to_flat())) for name, nodes in view.groups),
        )

    async def check(
        self,
        key: Subject,
        node: str,
        event: Event | None = None,
        *,
        direct: bool = False,
    ) -> bool:
        node = validate_node(node)
        view = await self._snapshot(key, event)
        return (
            view.own.check_permission(node) if direct else view.source(node) is not None
        )

    async def execute(
        self,
        kind: str,
        identifier: str,
        action: str,
        operation: str,
        target: str = "",
        value: str = "",
        *,
        confirmed: bool = False,
        actor: str = "",
    ) -> str:
        key = None if kind == "perm_group" else Subject(kind, identifier)
        if key is None:
            group_name(identifier)
        if key and action == "permission" and operation in ("list", "check"):
            view = await self._snapshot(key)
            if operation == "list":
                return "直接权限：\n" + (view.own.permissions_str or "无")
            source = view.source(validate_node(target))
            return f"持有该权限，来源：{source}" if source else "未持有该权限"
        async with self._writes:
            self._invalidate(key)
            try:
                attempt = 0
                while True:
                    attempt += 1
                    try:
                        async with storage.transaction(write=True) as db:
                            result = await self._apply(
                                db,
                                key,
                                identifier,
                                action,
                                operation,
                                target,
                                value,
                                confirmed,
                                actor,
                            )
                        return result
                    except (StaleDataError, IntegrityError) as exc:
                        if attempt == 3:
                            raise ValueError("数据冲突，请刷新后重试") from exc
            finally:
                self._invalidate(key)

    def _invalidate(self, key: Subject | None) -> None:
        self._generation += 1
        for cache in _events.values():
            if key is None:
                cache.snapshots.clear()
            else:
                cache.snapshots.pop(key, None)

    async def _apply(
        self,
        db: AsyncSession,
        key: Subject | None,
        identifier: str,
        action: str,
        op: str,
        target: str,
        value: str,
        confirmed: bool,
        actor: str,
    ) -> str:
        request = (
            key.kind if key else "perm_group",
            identifier,
            action,
            op,
            target,
            value,
        )
        row: Member | PermissionGroup | None
        if key is None:
            row = await storage.group(db, identifier)
            if action == "to" and op == "create":
                if row is not None:
                    raise ValueError("权限组已存在")
                db.add(PermissionGroup(name=identifier, permissions={}))
                return "权限组创建成功"
            if row is None:
                raise ValueError("权限组不存在")
            if action == "to" and op == "remove":
                if identifier in storage.DEFAULTS:
                    raise ValueError("不可删除默认组")
                members = (
                    await db.scalars(
                        select(Membership.member_id)
                        .where(Membership.group_id == row.id)
                        .order_by(Membership.member_id)
                        .with_for_update()
                    )
                ).all()
                if not await confirm_operation(
                    db,
                    actor,
                    confirmed,
                    (request, row.id, row.version, row.permissions, members),
                ):
                    return f"将删除 {identifier} 及其 {len(members)} 条成员关系，请在 120 秒内追加 confirm"
                await db.delete(row)
                return "权限组已删除"
            if action == "parent" and identifier == target:
                raise ValueError("不能从自身复制权限")
        else:
            row = await storage.member(db, key)
            if row is None:
                row = Member(
                    platform=key.platform,
                    kind=key.kind,
                    raw_id=key.raw_id,
                    permissions={},
                )
            if action == "perm_group":
                db.add(row)
                return await link(db, row, op, target)
        source_state = None
        before = dict(row.permissions)
        nodes = Permissions(dict(before))
        if action == "permission":
            if op == "list":
                return nodes.permissions_str or "无直接权限"
            if op == "check":
                return (
                    "持有该权限"
                    if nodes.check_permission(validate_node(target))
                    else "未持有该权限"
                )
            edit_nodes(nodes, op, target, value)
        elif action == "parent":
            nodes, source = await copy_nodes(db, nodes, op, target)
            source_state = (source.id, source.version, source.permissions)
        else:
            raise ValueError("不支持的操作")
        after = nodes.to_flat()
        if before == after:
            return "权限未变化"
        default = key is None and identifier in storage.DEFAULTS
        if (
            default or (action == "parent" and op in ("set", "del"))
        ) and not await confirm_operation(
            db,
            actor,
            confirmed,
            (request, row.id, row.version, before, after, source_state),
        ):
            scope = {"default": "所有用户", "default_group": "所有群聊"}.get(
                identifier, identifier
            )
            diff = sorted(
                k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
            )
            return f"将修改 {scope} 的 {len(diff)} 个节点：{', '.join(diff[:10])}。请在 120 秒内追加 confirm"
        row.permissions = after
        db.add(row)
        return "权限已更新"


service = PermissionService()
