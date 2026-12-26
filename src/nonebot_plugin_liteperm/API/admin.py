"""管理操作只信任超级用户或用户自身的授权。"""

from nonebot import get_driver
from nonebot.adapters.onebot.v11 import Event

from ..config import data_manager
from ..identity import resolve
from .rules import check_event


async def is_lp_admin(event: Event) -> bool:
    actor = resolve(event, "user")
    if not actor or not data_manager.config.enable:
        return False
    admins = get_driver().config.superusers
    return (
        actor.raw_id in admins
        or f"qq:{actor.raw_id}" in admins
        or await check_event(event, "user", "lp.admin", direct=True)
    )


is_lp_admin_for = is_lp_admin
