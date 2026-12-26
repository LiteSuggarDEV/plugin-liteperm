from nonebot.plugin import PluginMetadata, require

require("nonebot_plugin_localstore")
require("nonebot_plugin_orm")
from . import command_manager, config, on_init
from .commands import lp_chat_group, lp_perm_group, lp_user, main
from .identity import Subject
from .service import service

__all__ = [
    "Subject",
    "command_manager",
    "config",
    "lp_chat_group",
    "lp_perm_group",
    "lp_user",
    "main",
    "on_init",
    "service",
]

__plugin_meta__ = PluginMetadata(
    name="LitePerm 权限管理插件",
    description="基于权限节点与权限组的异步权限管理插件。",
    usage="lp help",
    homepage="https://github.com/LiteSuggarDEV/plugin-liteperm/",
    type="library",
    supported_adapters={"~onebot.v11"},
)
