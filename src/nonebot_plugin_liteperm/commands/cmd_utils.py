from typing import Literal

from nonebot import logger

from ..service import service

Kind = Literal["user", "group", "perm_group"]
KINDS: dict[str, Kind] = {
    "user": "user",
    "chat_group": "group",
    "perm_group": "perm_group",
}

# 参数个数不含主体、动作、操作及末尾的确认标记。
COMMON = {
    "permission": {"list": 0, "check": 1, "del": 1, "unset": 1, "set": 2},
    "parent": {"add": 1, "set": 1, "del": 1},
}
MEMBER = {**COMMON, "perm_group": {"add": 1, "del": 1}}
PERM_GROUP = {**COMMON, "to": {"create": 0, "remove": 0}}


def usage(kind: Kind) -> str:
    prefix = {
        "user": "lp user <QQ号>",
        "group": "lp chat_group <群号>",
        "perm_group": "lp perm_group <权限组名>",
    }[kind]
    specific = (
        "to create|remove（创建或删除权限组）"
        if kind == "perm_group"
        else "perm_group add|del <权限组名>（动态关联）"
    )
    return f"""用法：{prefix} 后接以下任一操作：
permission list（直接节点）
permission check <节点>（有效权限）
permission set <节点> true|false
permission del <节点>（删除子树）
permission unset <节点>（仅删除该节点）
parent add|set|del <源权限组>（补缺、覆盖或按键删除）
{specific}
如提示确认，请核对预览后在原命令末尾追加 confirm。"""


async def dispatch(kind: Kind, args: list[str]) -> str:
    if not args or args == ["help"]:
        return usage(kind)
    if len(args) < 3:
        return f"❌ 参数不足。\n{usage(kind)}"

    identifier, action, operation, *params = args
    actions = PERM_GROUP if kind == "perm_group" else MEMBER
    count = actions.get(action, {}).get(operation)
    if count is None:
        return f"❌ 不支持该操作。\n{usage(kind)}"

    # 仅将额外的末尾参数识别为确认，允许节点或组本身名为 confirm。
    confirmed = (
        len(params) == count + 1
        and params[-1] == "confirm"
        and (
            (action == "permission" and operation in {"set", "del", "unset"})
            or (action == "parent" and (operation != "add" or kind == "perm_group"))
            or (action == "to" and operation == "remove")
        )
    )
    if confirmed:
        params.pop()
    if len(params) != count:
        return f"❌ 参数个数错误。\n{usage(kind)}"

    target = params[0] if params else ""
    value = params[1] if count == 2 else ""
    try:
        if confirmed:
            return await service.execute(
                kind, identifier, action, operation, target, value, confirmed=True
            )
        return await service.execute(kind, identifier, action, operation, target, value)
    except ValueError as exc:
        return f"❌ 操作失败：{exc}"
    except Exception:
        logger.exception("LitePerm 权限操作失败：{} {} {}", kind, action, operation)
        return "❌ 权限服务暂时不可用，请稍后重试或联系管理员。"
