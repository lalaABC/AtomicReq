"""产物目录的唯一实现。

路径约定：`<数据根>/tenants/<tenant_id>/projects/<project_id>/prototypes/<prototype_id>/`。
越界校验的根是本项目目录（`projects/<project_id>`），不是整个产物根：桥接层拿到的
相对路径再刁钻，也只能落在本项目里。
所有函数在调用时读取 `paths` 里的数据根，测试可以 monkeypatch `paths.DATA_ROOT`。
"""

from __future__ import annotations

from pathlib import Path

from app.prototype import paths


class PathError(ValueError):
    """路径越界或非法。"""


def project_root(tenant_id: str, project_id: str) -> Path:
    """本项目目录；id 不是安全目录名时抛 PathError。"""
    try:
        return paths.project_dir(tenant_id, project_id)
    except ValueError as exc:
        raise PathError(str(exc)) from exc


def resolve_in_project(root: Path, relative: str | Path, *, label: str = "路径") -> Path:
    """把相对路径解析到本项目目录 root 内，越界则抛 PathError。"""
    raw = str(relative or "").strip()
    if not raw:
        raise PathError(f"{label}不能为空")
    base = root.resolve()
    candidate = (base / raw).resolve()
    if base not in candidate.parents:
        raise PathError(f"{label}必须位于本项目目录内：{raw}")
    return candidate


def iter_prototype_configs(tenant_id: str, project_id: str):
    """遍历本项目下所有原型的 config.js，产出 `(路径, 原型 id)`。"""
    root = paths.prototypes_dir(tenant_id, project_id)
    if not root.exists():
        return
    for config_path in sorted(root.glob("*/config.js")):
        yield config_path, config_path.parent.name
