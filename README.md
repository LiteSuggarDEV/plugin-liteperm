# NoneBot Plugin LitePerm 文档

<div align="center">
  <a href="https://github.com/JohnRichard4096/nonebot_plugin_liteperm/">
    <img src="https://github.com/user-attachments/assets/b5162036-5b17-4cf4-b0cb-8ec842a71bc6" width="200" alt="SuggarChat Logo">
  </a>
  <h1>LitePerm</h1>
  <h3>权限节点权限管理插件</h3>

  <p>
    <a href="https://pypi.org/project/nonebot-plugin-liteperm/">
      <img src="https://img.shields.io/pypi/v/nonebot-plugin-liteperm?color=blue&style=flat-square" alt="PyPI Version">
    </a>
    <a href="https://www.python.org/">
      <img src="https://img.shields.io/badge/python-3.10--3.13-blue?logo=python&style=flat-square" alt="Python Version">
    </a>
    <a href="https://nonebot.dev/">
      <img src="https://img.shields.io/badge/nonebot2-2.0.0rc4+-blue?style=flat-square" alt="NoneBot Version">
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/github/license/LiteSuggarDEV/plugin-liteperm?style=flat-square" alt="License">
    </a>
    <a href="https://qm.qq.com/q/PFcfb4296m">
      <img src="https://img.shields.io/badge/QQ%E7%BE%A4-1002495699-blue?style=flat-square" alt="QQ Group">
    </a>
  </p>
</div>


基于权限节点+特殊权限+权限组的依赖权限管理插件！

>本项目灵感来自于[LuckPerms](https://github.com/LuckPerms/LuckPerms)

## 特性

- 节点权限管理
- 特殊权限管理
- 权限组管理
- 用户/群 权限分配

## 快速开始

### 安装

- 使用nb-cli安装

  ```bash
  nb plugin install nonebot-plugin-liteperm
  ```

- 使用uv安装

  ```bash
  uv add nonebot-plugin-liteperm
  ```

### 启用

修改`pyproject.toml`，在`[tool.nonebot]`下的`plugins = ["nonebot_plugin_liteperm"]`添加插件

## 内置权限节点

| 权限节点 | 权限描述 |
| --- | --- |
| `lp.admin` | 仅用户自身命中时授予管理权，也支持 NoneBot SUPERUSERS |

## 0.2.0 配置和升级

仅支持 OneBot V11。安装依赖后按 nonebot-plugin-orm 的流程执行 `nb orm upgrade` 更新数据库（默认 SQLite），再启动机器人。首次部署请配置 SUPERUSERS。用户与聊天群分开存储，支持裸数字 ID 和 qq:数字。

从 0.1.x 升级时先停写并备份 localstore 配置、数据目录和数据库。保留原路径下的 user_data、group_data、permission_groups。首次检测到旧数据时，启动会报告问题及摘要，**未审核不会导入**。处理冲突、缺组和非法数据，尤其核对全局星号是否会扩大管理员范围。审核后在本插件的 config.toml 追加或更新：

```toml
enable = true       # 管理命令开关，不影响普通权限检查
event_cache = false  # 默认关闭，仅单进程可启用；已有多进程配置需手动关闭
import_digest = "填入预检输出的完整摘要"
```

重启后单事务导入，仅允许空的 LitePerm 库。同批次不重复写入，原 JSON 不被删除。核对成功后可移出三个旧目录并清空摘要。回退须停写、恢复备份与旧版本；新库的变更不会自动写回旧文件。

## 管理示例

按机器人配置添加命令前缀。先创建权限组，再授予节点并动态关联用户：

```text
lp perm_group editor to create
lp perm_group editor permission set article.* true
lp user 123456 perm_group add editor
lp user 123456 permission check article.edit
lp chat_group 654321 permission list
lp user help
```

- 用户自动继承 default，聊天群自动继承 default_group。修改默认组、删除权限组或覆盖/移除复制的权限时，由同一操作者核对预览后，在 120 秒内原样重发并追加 confirm。只保留该操作者最近一次预览；目标、来源或待删除组的成员关系有变化时须重新预览。
- permission check 检查有效授权；list 仅列直接节点。父节点、末段通配和全局 * 均可授权。false 不覆盖其他来源的 true。del 删除子树，unset 仅删除精确键。
- perm_group add/del 是动态关系；parent add/set/del 是一次性复制缺失键、覆盖全部直接权限、按来源的键删除，不追踪原始来源。
- 管理入口只检查 SUPERUSERS 和用户自身的 lp.admin（含父节点和通配符），群、权限组和默认组不能授予管理权。

## 插件调用

```python
from nonebot import require
require("nonebot_plugin_liteperm")
from nonebot_plugin_liteperm import Subject, service
from nonebot_plugin_liteperm.API.rules import UserPermissionChecker, any_has_permission

user_rule = UserPermissionChecker("article.edit").checker()
user_or_group = any_has_permission("article.edit")

async def can_edit(uid: str) -> bool:
    return await service.check(Subject("user", uid), "article.edit")
```

旧同步 data_manager 文件读写接口已移除。受信任的插件可调用异步 service.execute 进行管理操作；需确认的操作须在预览与确认时传入相同的 actor（操作者 ID），第二次传 confirmed=True。该内部接口不检查调用方身份，转发用户输入前必须先鉴权。

## 文档

[点击前往](https://docs.suggar.top/project/liteperm/)
