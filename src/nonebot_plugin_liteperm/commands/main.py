from nonebot.adapters.onebot.v11 import Message, MessageEvent
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from ..API.admin import is_lp_admin
from ..command_manager import command
from .cmd_utils import KINDS, dispatch

HELP = """LitePerm 权限管理
lp user <QQ号> …
lp chat_group <群号> …
lp perm_group <权限组名> …
在子命令后输入 help 查看用法，例如 lp user help。"""


@command.command((), permission=is_lp_admin).handle()
async def lp(
    event: MessageEvent, matcher: Matcher, args: Message = CommandArg()
) -> None:
    # 即使 COMMAND_SEP 不包含空格，也接受原来的空格分隔写法。
    parts = args.extract_plain_text().split()
    if parts and (kind := KINDS.get(parts[0])):
        await matcher.finish(await dispatch(event.get_user_id(), kind, parts[1:]))
    await matcher.finish(HELP)
