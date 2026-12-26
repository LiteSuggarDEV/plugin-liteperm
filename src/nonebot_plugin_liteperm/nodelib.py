"""Flat permission nodes with a backwards-compatible tree facade."""

import json
from collections.abc import Mapping
from typing import Any

from typing_extensions import Self


def validate_node(node: str) -> str:
    if not isinstance(node, str) or not node or any(c.isspace() for c in node):
        raise ValueError(f"Invalid permission node: {node!r}")
    parts = node.split(".")
    if "" in parts or ("*" in node and (parts[-1] != "*" or node.count("*") != 1)):
        raise ValueError(f"Invalid permission node: {node!r}")
    return node


def _flatten(data: Mapping[str, Any]) -> dict[str, bool]:
    if not isinstance(data, Mapping):
        raise ValueError("Permissions must be an object")
    if all(isinstance(value, bool) for value in data.values()):
        return {validate_node(key): value for key, value in data.items()}

    result: dict[str, bool] = {}

    def visit(tree: Mapping[str, Any], prefix: str) -> None:
        for part, item in tree.items():
            if (
                not isinstance(part, str)
                or "." in part
                or not isinstance(item, Mapping)
            ):
                raise ValueError(f"Invalid tree entry or flat key conflict: {part!r}")
            node = validate_node(prefix + part)
            if not item or item.keys() - {
                "has_permission",
                "explicit_hasnt",
                "children",
            }:
                raise ValueError(f"Invalid tree fields at {node}")
            allow = item.get("has_permission", False)
            deny = item.get("explicit_hasnt", False)
            if (
                not isinstance(allow, bool)
                or not isinstance(deny, bool)
                or (allow and deny)
            ):
                raise ValueError(f"Invalid permission flags at {node}")
            if allow or deny:
                result[node] = allow
            children = item.get("children", {})
            if not isinstance(children, Mapping):
                raise ValueError(f"Invalid children at {node}")
            visit(children, node + ".")

    visit(data, "")
    return result


class Permissions:
    def __init__(self, permissions_data: Mapping[str, Any] | None = None) -> None:
        self._nodes = _flatten({} if permissions_data is None else permissions_data)

    def __str__(self) -> str:
        return json.dumps(self.dump_data())

    def to_flat(self) -> dict[str, bool]:
        return self._nodes.copy()

    @property
    def node_dict(self) -> dict[str, bool]:
        return self.to_flat()

    def set_permission(
        self, node: str, has_permission: bool, has_parent: bool = False
    ) -> Self:
        validate_node(node)
        if not isinstance(has_permission, bool) or not isinstance(has_parent, bool):
            raise ValueError("Permission flags must be boolean")
        if has_parent:
            # The old tree only granted newly created parents, not existing
            # structural nodes or ancestors with explicit false values.
            for index, char in enumerate(node):
                if char == ".":
                    parent = node[:index]
                    if parent not in self._nodes and not any(
                        key.startswith(parent + ".") for key in self._nodes
                    ):
                        self._nodes[parent] = True
        self._nodes[node] = has_permission
        return self

    def check_permission(self, node: str) -> bool:
        validate_node(node)
        if self._nodes.get("*") or self._nodes.get(node):
            return True
        for index, char in enumerate(node):
            if char == ".":
                parent = node[:index]
                if self._nodes.get(parent) or self._nodes.get(parent + ".*"):
                    return True
        return False

    def unset(self, node: str) -> Self:
        """Remove exactly one direct setting, leaving descendants untouched."""
        self._nodes.pop(validate_node(node), None)
        return self

    def del_permission(self, node: str) -> Self:
        """Legacy subtree deletion; use unset() to remove a single node."""
        prefix = validate_node(node) + "."
        self._nodes = {
            key: value
            for key, value in self._nodes.items()
            if key != node and not key.startswith(prefix)
        }
        return self

    def dump_data(self) -> dict[str, Any]:
        tree: dict[str, Any] = {}
        for node, value in self._nodes.items():
            children = tree
            for part in node.split("."):
                entry = children.setdefault(
                    part,
                    {"has_permission": False, "explicit_hasnt": False, "children": {}},
                )
                children = entry["children"]
            entry["has_permission"] = value
            entry["explicit_hasnt"] = not value
        return tree

    @property
    def data(self) -> dict[str, Any]:
        return self.dump_data()

    @data.setter
    def data(self, data: Mapping[str, Any]) -> None:
        self._nodes = _flatten(data)

    permissions_data = data

    def dump_to_file(self, filename: str) -> None:
        with open(filename, "w", encoding="utf-8") as stream:
            json.dump(self.dump_data(), stream, indent=4)

    def load_from_json(self, filename: str) -> None:
        with open(filename, encoding="utf-8") as stream:
            self.data = json.load(stream)

    def from_perm_str(self, perm_str: str) -> None:
        updates: dict[str, bool] = {}
        for line in perm_str.splitlines():
            if not line.strip():
                continue
            node, value = line.split()
            if value.lower() not in {"true", "false"}:
                raise ValueError(f"Invalid permission value: {value!r}")
            updates[validate_node(node)] = value.lower() == "true"
        self._nodes.update(updates)

    @property
    def permissions_str(self) -> str:
        return "".join(
            f"{node} {'true' if value else 'false'}\n"
            for node, value in self._nodes.items()
        )

    @property
    def perm_str(self) -> str:
        return self.permissions_str
