"""桥接层的落盘上下文：目录只由服务端注入的 租户 + 项目 + 原型 id 推导。

服务端启动 prototype-agent 子进程时注入环境变量；桥接子进程继承后据此推导目录。
模型传不了路径，注入缺失直接报错，不回落默认路径。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.prototype import paths
from app.prototype.core import workspace


class BridgeError(Exception):
    """可以直接回传给 agent 的业务错误，面向模型修复而非堆栈。"""


@dataclass(frozen=True)
class RunContext:
    """本次运行的落盘上下文：全部来自服务端注入，模型传不了路径。"""

    tenant_id: str
    project_id: str
    prototype_id: str
    project_root: Path
    output: Path

    @property
    def viewer(self) -> str:
        return f"/prototype-viewer/{self.prototype_id}"

    def resolve(self, relative: str, *, label: str = "路径") -> Path:
        """相对本次落盘目录解析；越出本项目目录直接拒绝。"""
        try:
            return workspace.resolve_in_project(
                self.project_root,
                self.output.relative_to(self.project_root) / relative,
                label=label,
            )
        except workspace.PathError as exc:
            raise BridgeError(str(exc)) from exc


def require_context() -> RunContext:
    """服务端启动子进程时注入本次运行的原型 id；注入缺失直接报错，不回落默认路径。"""
    injected = {
        name: os.environ.get(name, "").strip()
        for name in ("PROTOTYPE_TENANT_ID", "PROTOTYPE_PROJECT_ID", "PROTOTYPE_ID")
    }
    missing = [name for name, value in injected.items() if not value]
    if missing:
        raise BridgeError(f"缺少服务端注入的本次运行原型（{'、'.join(missing)}），拒绝落盘")
    tenant_id, project_id, prototype_id = injected.values()
    run_id = os.environ.get("PROTOTYPE_RUN_ID", "").strip()
    try:
        return RunContext(
            tenant_id=tenant_id,
            project_id=project_id,
            prototype_id=prototype_id,
            project_root=workspace.project_root(tenant_id, project_id),
            output=(
                paths.prototype_staging_dir(tenant_id, project_id, prototype_id, run_id)
                if run_id
                else paths.prototype_dir(tenant_id, project_id, prototype_id)
            ),
        )
    except ValueError as exc:
        raise BridgeError(str(exc)) from exc


def page_target(ctx: RunContext, relative: str) -> Path:
    """页面文件路径：必须落在本次落盘目录的 pages/ 下（本项目目录之内）。"""
    target = ctx.resolve(f"pages/{relative}", label="页面路径")
    if not target.is_relative_to((ctx.output / "pages").resolve()):
        raise BridgeError(f"页面路径越界：{relative}")
    return target
