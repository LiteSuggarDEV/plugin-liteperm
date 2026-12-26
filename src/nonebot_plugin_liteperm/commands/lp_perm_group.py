from nonebot.adapters.onebot.v11 import Message, MessageEvent
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from ..API.admin import is_lp_admin
from ..command_manager import command
from .cmd_utils import dispatch


@command.command("perm_group", permission=is_lp_admin).handle()
async def lp_perm_group(
    event: MessageEvent, matcher: Matcher, args: Message = CommandArg()
) -> None:
    await matcher.finish(
        await dispatch(
            event.get_user_id(), "perm_group", args.extract_plain_text().split()
        )
    )
