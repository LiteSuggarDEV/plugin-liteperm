from nonebot.adapters.onebot.v11 import Message, MessageEvent
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from ..API.admin import is_lp_admin
from ..command_manager import command
from .cmd_utils import dispatch


@command.command("user", permission=is_lp_admin).handle()
async def lp_user(
    event: MessageEvent, matcher: Matcher, args: Message = CommandArg()
) -> None:
    await matcher.finish(
        await dispatch(event.get_user_id(), "user", args.extract_plain_text().split())
    )
