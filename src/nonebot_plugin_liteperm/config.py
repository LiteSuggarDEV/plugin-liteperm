"""保留原 TOML 路径；旧 JSON 数据仅供显式迁移读取。"""

from pathlib import Path

import tomli
import tomli_w
from nonebot_plugin_localstore import get_plugin_config_dir, get_plugin_data_dir
from pydantic import BaseModel, Field

plugin_data_dir = get_plugin_data_dir()
config_dir = get_plugin_config_dir()


class Config(BaseModel, extra="allow"):
    enable: bool = Field(default=True, description="启用管理命令")
    event_cache: bool = Field(
        default=True, description="事件内复用权限快照，多进程部署请关闭"
    )
    import_digest: str = Field(
        default="", description="审核旧数据后填入预检摘要以确认导入"
    )

    def save_to_toml(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tomli_w.dumps(self.model_dump()), encoding="utf-8")

    @classmethod
    def load_from_toml(cls, path: Path) -> "Config":
        if not path.exists():
            return cls()
        return cls.model_validate(tomli.loads(path.read_text(encoding="utf-8")))


class Data_Manager:
    config_path = config_dir / "config.toml"

    def __init__(self) -> None:
        self.config = Config()

    def init(self) -> None:
        self.config = Config.load_from_toml(self.config_path)
        if not self.config_path.exists():
            self.config.save_to_toml(self.config_path)

    def __getattr__(self, name: str):
        if name.startswith(("get_", "save_", "remove_")):
            raise AttributeError("已停止同步 JSON 读写，请改用异步 service 或 storage")
        raise AttributeError(name)


data_manager = Data_Manager()
