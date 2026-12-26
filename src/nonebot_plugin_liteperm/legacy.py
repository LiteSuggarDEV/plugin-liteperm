"""Read-only preflight of LitePerm's legacy localstore JSON files."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .identity import parse_id
from .nodelib import Permissions


@dataclass
class LegacyBatch:
    digest: str = ""
    members: dict[tuple[str, str], dict[str, bool]] = field(default_factory=dict)
    groups: dict[str, dict[str, bool]] = field(default_factory=dict)
    memberships: set[tuple[str, str, str]] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"重复 JSON 键: {key!r}")
        obj[key] = value
    return obj


def _group_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or len(name) > 255
        or name in {".", ".."}
        or not name.isprintable()
        or any(c.isspace() or c in "/\\" for c in name)
    ):
        raise ValueError(f"非法权限组名: {name!r}")
    if name in {"default", "default_group"}:
        raise ValueError(f"保留组名冲突: {name}，请先重命名并同步更新引用")
    return name


def _collect(batch: LegacyBatch, path: Path, kind: str, content: bytes) -> None:
    obj = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    if not isinstance(obj, dict) or not isinstance(obj.get("permissions"), dict):
        raise ValueError("缺少 permissions 对象或格式错误")
    fields = (
        {"permissions"}
        if kind == "permission_group"
        else {"permissions", "permission_groups"}
    )
    if extras := obj.keys() - fields:
        raise ValueError(f"无法转换的字段: {sorted(extras)}")
    nodes = Permissions(obj["permissions"]).to_flat()
    if "*" in nodes:
        batch.warnings.append(f"{path}: 全局星号 * = {nodes['*']}，请审核授权范围")
        if kind == "user" and nodes["*"]:
            batch.warnings.append(f"{path}: 用户自身 * 现可授予 lp.admin 管理权限")
    if "liteperm.admin" in nodes:
        batch.warnings.append(f"{path}: 旧文档节点 liteperm.admin 不会转换为 lp.admin")
    if kind != "user" and nodes.get("lp.admin"):
        batch.warnings.append(f"{path}: 非用户直接授权的 lp.admin 不授予管理权限")

    if kind == "permission_group":
        name = _group_name(path.stem)
        if name in batch.groups:
            raise ValueError(f"重复权限组: {name}")
        batch.groups[name] = nodes
        return

    raw_id = parse_id(path.stem)
    if (kind, raw_id) in batch.members:
        raise ValueError(f"规范化后主体重复: {kind} {raw_id}")
    batch.members[kind, raw_id] = nodes
    names = obj.get("permission_groups", [])
    if not isinstance(names, list):
        raise ValueError("permission_groups 必须为列表")
    for name in names:
        name = _group_name(name)
        if name not in batch.groups:
            raise ValueError(f"引用不存在的权限组: {name}")
        relation = (kind, raw_id, name)
        if relation in batch.memberships:
            batch.warnings.append(f"{path}: 重复权限组关系已去重: {name}")
        batch.memberships.add(relation)


def _review_grants(batch: LegacyBatch) -> None:
    """对照旧版匹配顺序，定位全局通配或原检查异常影响的主体。"""
    related: dict[tuple[str, str], list[str]] = {}
    for kind, raw, name in batch.memberships:
        related.setdefault((kind, raw), []).append(name)
    for key, own in batch.members.items():
        sources = [batch.groups[name] for name in related.get(key, [])]
        combined = {
            k: True for source in [own, *sources] for k, v in source.items() if v
        }
        new = Permissions(combined)
        probes = {"lp.admin", "__liteperm_unassigned__"}
        for node in combined:
            parts = node.split(".")
            for end in range(1, len(parts) + 1):
                prefix = ".".join(parts[:end])
                probes.add(prefix)
                if not prefix.endswith("*"):
                    probes.add(prefix + ".__liteperm_child__")
        # 旧版根通配只对字面量 * 生效。旧检查器在组未命中时会误读整个主体。
        old = Permissions({k: v for k, v in combined.items() if k != "*"})
        old_groups = Permissions(
            {k: True for group in sources for k, v in group.items() if v and k != "*"}
        )
        expanded = sorted(
            n
            for n in probes
            if n != "*" and new.check_permission(n) and not old.check_permission(n)
        )
        uncertain = sorted(
            n
            for n in probes
            if n != "*"
            and old.check_permission(n)
            and not old_groups.check_permission(n)
        )
        for label, names in (
            ("新增授权", expanded),
            ("旧规则不可判定，新版允许", uncertain),
        ):
            if names:
                batch.warnings.append(
                    f"{key[0]}:{key[1]} {label}，命中 {len(names)} 个探针，示例：{', '.join(names[:5])}"
                )


def scan(root: Path) -> LegacyBatch:
    """Validate one localstore data directory without changing it or importing ORM."""
    if not root.is_dir():
        raise ValueError(f"旧数据目录不存在或不可访问: {root}")
    batch = LegacyBatch()
    digest = hashlib.sha256()
    errors: list[str] = []
    # Load groups first, so every reference can be verified before import.
    for folder, kind in (
        ("permission_groups", "permission_group"),
        ("user_data", "user"),
        ("group_data", "group"),
    ):
        directory = root / folder
        try:
            if directory.is_symlink() or directory.resolve().parent != root.resolve():
                raise ValueError("旧数据目录不能为链接或指向目录外")
            paths = sorted(directory.iterdir(), key=lambda item: item.name)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(f"{directory}: {exc}")
            continue
        for path in paths:
            try:
                if path.is_symlink() or not path.is_file():
                    raise ValueError("旧数据目录只接受普通文件")
                if not path.name.lower().endswith(".json"):
                    continue
                if path.name.lower() == ".json":
                    raise ValueError("文件名缺少主体 ID 或权限组名")
                content = path.read_bytes()
                # Frame each relative path and its exact bytes unambiguously.
                for block in (path.relative_to(root).as_posix().encode(), content):
                    digest.update(len(block).to_bytes(8, "big"))
                    digest.update(block)
                _collect(batch, path, kind, content)
            except (OSError, ValueError, RecursionError) as exc:
                errors.append(f"{path}: {exc}")
    if errors:
        raise ValueError("\n".join(errors))
    _review_grants(batch)
    batch.digest = digest.hexdigest()
    return batch
