"""命令、迁移和事件统一使用同一主体标识。"""

from dataclasses import dataclass

from nonebot.adapters.onebot.v11 import Event, PrivateMessageEvent

from .utils import GroupEvent


def parse_id(value: str) -> str:
    raw = value.strip().removeprefix("qq:")
    if not raw.isascii() or not raw.isdigit() or len(raw) > 32 or not int(raw):
        raise ValueError("请提供有效的 QQ 数字 ID 或 qq:ID")
    return str(int(raw))


@dataclass(frozen=True)
class Subject:
    kind: str
    raw_id: str
    platform: str = "qq"

    def __post_init__(self) -> None:
        if self.kind not in ("user", "group") or self.platform != "qq":
            raise ValueError("未知主体类型或平台")
        object.__setattr__(self, "raw_id", parse_id(self.raw_id))

    @property
    def default_group(self) -> str:
        return "default" if self.kind == "user" else "default_group"


def resolve(event: Event, kind: str) -> Subject | None:
    if not isinstance(event, Event) or event.get_type() == "meta_event":
        return None
    if kind == "group" and not isinstance(event, GroupEvent):
        return None
    try:
        raw = (
            event.get_user_id() if kind == "user" else getattr(event, "group_id", None)
        )
        return Subject(kind, str(raw)) if raw else None
    except (ValueError, NotImplementedError):
        return None


def is_private(event: Event) -> bool:
    return isinstance(event, PrivateMessageEvent)
