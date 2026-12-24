"""pi agent 调用原型后端能力的 JSON 桥接调度入口。

页面与主题落盘逻辑位于 `agent_bridge_pages.py`，落盘目录的推导位于
`bridge_context.py`；本模块负责命令分发、规划校验、业务端识别、项目巡检、
规格解析与离线打包。
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

from app.prototype import components_guard, html_guard
from app.prototype.agent_bridge_components import (
    action_read_components,
    action_write_components,
    read_components_meta,
)
from app.prototype.agent_bridge_pages import (
    CHANNEL_DIR,
    action_finalize_config,
    action_read_page,
    action_revise_page,
    action_revise_region,
    action_write_page,
    action_write_theme,
    read_theme_meta,
)
from app.prototype.bridge_context import BridgeError, RunContext, require_context
from app.prototype.core import endpoints as endpoint_core
from app.prototype.core import project_config, workspace
from app.services import project_memory_catalog

__all__ = [
    "ACTIONS",
    "CHANNEL_DIR",
    "BridgeError",
    "RunContext",
    "action_detect_endpoints",
    "action_finalize_config",
    "action_inspect_project",
    "action_list_projects",
    "action_package",
    "action_parse_spec",
    "action_plan_check",
    "action_read_components",
    "action_read_page",
    "action_read_theme",
    "action_revise_page",
    "action_revise_region",
    "action_write_components",
    "action_write_page",
    "action_write_theme",
    "dispatch",
    "require_context",
]


def _validate_shared_components(raw: object) -> tuple[list[dict], list[str]]:
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["sharedComponents 必须是数组"]
    issues: list[str] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            issues.append(f"第 {index} 个共用组件不是对象")
            continue
        cid = str(item.get("id") or "").strip()
        if not cid:
            issues.append(f"第 {index} 个共用组件缺少 id")
        elif cid in seen_ids:
            issues.append(f"共用组件 id 重复：{cid}")
        seen_ids.add(cid)
        if not str(item.get("name") or "").strip():
            issues.append(f"共用组件 {cid or index} 缺少名称")
    return components_guard.normalize_components_catalog(raw), issues


def action_plan_check(payload: dict) -> dict:
    """检查规划结果（页面清单 + 可选共用组件清单）是否足以生成，返回问题清单。"""
    pages = payload.get("pages") or []
    issues: list[str] = []
    seen: set[str] = set()
    seen_channel_names: set[tuple[str, str]] = set()
    if not isinstance(pages, list) or not pages:
        issues.append("pages 为空，至少需要一个页面")
        pages = []
    for index, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            issues.append(f"第 {index} 个页面不是对象")
            continue
        pid = str(page.get("id") or "").strip()
        if not pid:
            issues.append(f"第 {index} 个页面缺少 id")
        elif pid in seen:
            issues.append(f"页面 id 重复：{pid}")
        seen.add(pid)
        name = str(page.get("name") or page.get("title") or "").strip()
        if not name:
            issues.append(f"页面 {pid or index} 缺少名称")
        else:
            channel = str(page.get("channel") or pid[:1]).strip().lower()
            key = (channel, name.lower())
            if key in seen_channel_names:
                issues.append(f"同端存在重名页面「{name}」，请按具体页面职责区分命名")
            seen_channel_names.add(key)
        if not str(page.get("module") or "").strip():
            issues.append(f"页面 {pid or index} 缺少 module，导航将无法分组")
    raw_components = payload.get("sharedComponents")
    if raw_components is None:
        raw_components = payload.get("shared_components")
    normalized_components, comp_issues = _validate_shared_components(raw_components)
    issues.extend(comp_issues)
    return {
        "ok": True,
        "data": {
            "valid": not issues,
            "issues": issues,
            "pageCount": len(pages),
            "sharedComponentCount": len(normalized_components),
            "sharedComponents": normalized_components,
        },
    }


def action_detect_endpoints(payload: dict) -> dict:
    text = str(payload.get("text") or payload.get("prompt") or "")
    pages = payload.get("pages") or []
    if not isinstance(pages, list):
        pages = []
    return {"ok": True, "data": endpoint_core.detect_endpoints(text, pages)}


def action_inspect_project(payload: dict) -> dict:
    """读取本次运行原型的路由、导航分组与主题摘要（不接受任何路径参数）。"""
    ctx = require_context()
    output = ctx.output
    config_path = output / project_config.CONFIG_NAME
    if not config_path.exists():
        raise BridgeError(f"项目不存在或缺少 config.js：{ctx.prototype_id}")
    config = project_config.parse_config_js(config_path)
    return {
        "ok": True,
        "data": {
            "prototypeId": ctx.prototype_id,
            "project": config.get("project") or {},
            "routes": config.get("routes") or [],
            "nav": project_config.build_nav_groups(config),
            "theme": read_theme_meta(output),
            "hasThemeCss": (output / html_guard.THEME_CSS_REL).is_file(),
            "components": read_components_meta(output),
            "hasComponentsJs": (output / components_guard.COMPONENTS_JS_REL).is_file(),
            "viewer": ctx.viewer,
        },
    }


def action_read_theme(payload: dict) -> dict:
    """读本次运行原型的共享主题 CSS（供编排器复用已有主题，不向模型暴露路径）。"""
    ctx = require_context()
    css_path = ctx.output / html_guard.THEME_CSS_REL
    css = css_path.read_text(encoding="utf-8").strip() if css_path.is_file() else ""
    return {"ok": True, "data": {"css": css}}


def action_list_projects(payload: dict) -> dict:
    """只列本项目的原型。"""
    ctx = require_context()
    projects = []
    for config_path, prototype_id in workspace.iter_prototype_configs(
        ctx.tenant_id, ctx.project_id
    ):
        config = project_config.parse_config_js(config_path)
        project = config.get("project") or {}
        projects.append(
            {
                "id": prototype_id,
                "name": project.get("name") or project.get("title") or prototype_id,
                "pages": project_config.count_pages(config),
                "viewer": f"/prototype-viewer/{prototype_id}",
            }
        )
    return {"ok": True, "data": {"count": len(projects), "projects": projects}}


def action_parse_spec(payload: dict) -> dict:
    from app.prototype.parse_spec import extract_text, parse_spec

    pdf_path = str(payload.get("pdf") or "").strip()
    if not pdf_path:
        raise BridgeError("需要 pdf 路径")
    pdf = Path(pdf_path).expanduser().resolve()
    if not pdf.exists():
        raise BridgeError(f"找不到 PDF：{pdf}")
    pages = parse_spec(extract_text(pdf))
    return {"ok": True, "data": {"count": len(pages), "pages": pages}}


def action_read_project_memories(payload: dict) -> dict:
    """只读当前项目已生效的记忆：目录（红线全文+索引）与可选的关键词召回。

    落盘上下文里的租户与项目由服务端注入，模型传不了租户；RLS 绑定短会话事务。
    """
    from contextlib import contextmanager

    ctx = require_context()
    query = str(payload.get("query") or "").strip() or None
    limit = payload.get("limit") if isinstance(payload.get("limit"), int) else None
    raw_categories = payload.get("categories")
    categories = (
        [str(item).strip() for item in raw_categories if str(item).strip()]
        if isinstance(raw_categories, list)
        else None
    )

    @contextmanager
    def _session():
        from sqlmodel import Session

        from app.core.db import engine
        from app.core.rls_context import current_tenant_id

        token = current_tenant_id.set(ctx.tenant_id)
        try:
            with Session(engine) as session:
                yield session
        finally:
            current_tenant_id.reset(token)

    with _session() as session:
        catalog = project_memory_catalog.build_memory_catalog(
            session, ctx.tenant_id, ctx.project_id
        )
        items = None
        if query or categories:
            items = project_memory_catalog.read_project_memories(
                session,
                ctx.tenant_id,
                ctx.project_id,
                query=query,
                categories=categories,
                limit=limit or 10,
            )["items"]
    return {"ok": True, "data": {"catalog": catalog, "items": items}}


def action_package(payload: dict) -> dict:
    """把本次运行原型打成离线 ZIP，落在原型目录下的 dist/（不接受任何路径参数）。"""
    from app.prototype import package_prototype

    ctx = require_context()
    output = ctx.output
    if not output.exists():
        raise BridgeError(f"项目目录不存在：{ctx.prototype_id}")
    saved = sys.argv
    try:
        sys.argv = ["package_prototype", "--project", str(output), "--out", str(output / "dist")]
        # 打包器往 stdout 打印进度，而 stdout 是桥接的 JSON 通道，必须隔开。
        with contextlib.redirect_stdout(io.StringIO()):
            package_prototype.main()
    finally:
        sys.argv = saved
    return {"ok": True, "data": {"prototypeId": ctx.prototype_id, "zipDir": "dist"}}


ACTIONS = {
    "plan_check": action_plan_check,
    "detect_endpoints": action_detect_endpoints,
    "write_theme": action_write_theme,
    "write_components": action_write_components,
    "write_page": action_write_page,
    "finalize_config": action_finalize_config,
    "read_page": action_read_page,
    "read_project_memories": action_read_project_memories,
    "revise_page": action_revise_page,
    "inspect_project": action_inspect_project,
    "read_theme": action_read_theme,
    "read_components": action_read_components,
    "revise_region": action_revise_region,
    "list_projects": action_list_projects,
    "parse_spec": action_parse_spec,
    "package": action_package,
}


def dispatch(payload: dict) -> dict:
    action = str(payload.get("action") or "").strip()
    handler = ACTIONS.get(action)
    if handler is None:
        return {"ok": False, "error": f"未知 action：{action}；可用：{', '.join(sorted(ACTIONS))}"}
    try:
        return handler(payload)
    except BridgeError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - 回传可读错误给 agent
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def run_stdin() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as exc:
        sys.stdout.write(
            json.dumps({"ok": False, "error": f"JSON 解析失败：{exc}"}, ensure_ascii=False)
        )
        return 0
    if not isinstance(payload, dict):
        sys.stdout.write(
            json.dumps({"ok": False, "error": "输入必须是 JSON 对象"}, ensure_ascii=False)
        )
        return 0
    result = dispatch(payload)
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def run_stdio() -> int:
    """常驻 NDJSON 桥接模式：逐行读请求并返回同 id 响应，避免多页反复冷启动 Python。"""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(
                json.dumps(
                    {"id": req_id, "ok": False, "error": f"JSON 解析失败：{exc}"},
                    ensure_ascii=False,
                )
                + "\n"
            )
            sys.stdout.flush()
            continue
        if not isinstance(payload, dict):
            sys.stdout.write(
                json.dumps(
                    {"id": req_id, "ok": False, "error": "输入必须是 JSON 对象"},
                    ensure_ascii=False,
                )
                + "\n"
            )
            sys.stdout.flush()
            continue
        req_id = payload.get("id")
        result = dispatch(payload)
        sys.stdout.write(json.dumps({"id": req_id, **result}, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="pi agent 与原型生成器的桥接入口")
    parser.add_argument("--call", action="store_true", help="从 stdin 读 JSON 命令并返回结果")
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="常驻 NDJSON 模式，逐行接收带 id 的命令并回写同 id 响应",
    )
    args = parser.parse_args()
    if args.stdio:
        raise SystemExit(run_stdio())
    raise SystemExit(run_stdin())


if __name__ == "__main__":
    main()
