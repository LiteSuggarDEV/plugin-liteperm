"""兼容 NoneBot Rule/Permission；异常和未知事件不授予权限。"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from nonebot import logger
from nonebot.adapters.onebot.v11 import Event

from ..identity import is_private, resolve
from ..service import service
from ..utils import GroupEvent as GroupEvent


async def check_event(
    event: Event, kind: str, permission: str, *, direct: bool = False
) -> bool:
    key = resolve(event, kind)
    if key is None or not permission:
        return False
    try:
        return await service.check(key, permission, event, direct=direct)
    except Exception:
        logger.exception("LitePerm 权限检查失败，本次不授权")
        return False


@dataclass
class PermissionChecker:
    permission: str = ""

    def checker(self) -> Callable[[Event], Awaitable[bool]]:
        permission = self.permission

        async def check(event: Event) -> bool:
            return await self._check_permission(event, permission)

        return check

    async def _check_permission(self, event: Event, perm: str) -> bool:
        raise NotImplementedError


class UserPermissionChecker(PermissionChecker):
    async def _check_permission(self, event: Event, perm: str) -> bool:
        return await check_event(event, "user", perm)


@dataclass
class GroupPermissionChecker(PermissionChecker):
    only_group: bool = True

    async def _check_permission(self, event: Event, perm: str) -> bool:
        if is_private(event):
            return not self.only_group
        return await check_event(event, "group", perm)


async def has_any_permission(target: Event, permission: str) -> bool:
    return await check_event(target, "group", permission) or await check_event(
        target, "user", permission
    )


def any_has_permission(permission: str) -> Callable[[Event], Awaitable[bool]]:
    async def check(event: Event) -> bool:
        return await has_any_permission(event, permission)

    return check
