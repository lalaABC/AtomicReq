"""原型 Agent 并发/超时预算配置与 Node 命令行组装。"""

from __future__ import annotations

import sys
from typing import Any

from app.core.config import settings
from app.models import Prototype, PrototypeRun
from app.prototype import paths
from app.prototype.core import endpoints as endpoint_core
from app.services import ai_config_service, guard_rules

DEFAULT_PAGE_CONCURRENCY = 5


def default_page_concurrency() -> int:
    """从后台硬规则读取单任务并发页数（缺省回退 5）。"""
    try:
        return max(1, min(8, int(guard_rules.get_int("prototype.pageConcurrency"))))
    except Exception:  # noqa: BLE001
        return DEFAULT_PAGE_CONCURRENCY


def generation_timeout_seconds(page_count_hint: int) -> int:
    """按阶段 1 基础预算 + 并发波次预算计算总超时，跟随后台单页超时与并发配置动态缩放。"""
    pages = max(1, int(page_count_hint or 1))
    concurrency = default_page_concurrency()
    try:
        page_budget = max(120, int(guard_rules.get_int("prototype.pageTimeoutSeconds")) + 35)
    except Exception:  # noqa: BLE001
        page_budget = 120
    waves = max(1, (pages + concurrency - 1) // concurrency)
    return max(300, 150 + waves * page_budget)


_ENDPOINT_TO_SKILL: dict[str, str] = {
    "admin": "ui-admin",
    "mobile": "ui-mobile",
    "screen": "ui-screen",
}


def _skills_for_endpoints(raw_endpoints: list[Any]) -> list[str]:
    normalized = endpoint_core.normalize_endpoints([str(x) for x in raw_endpoints], strict=False)
    skills: list[str] = []
    for item in normalized:
        skill = _ENDPOINT_TO_SKILL.get(item)
        if skill and skill not in skills:
            skills.append(skill)
    return skills


def _format_req_item(item: dict[str, Any]) -> str:
    parts = [f"{item.get('name') or ''}[{item.get('module') or ''}/{item.get('terminal') or ''}]"]
    for label, key, limit in (("字段", "fields", 8), ("操作", "actions", 6), ("状态", "states", 6)):
        values = item.get(key) or []
        if values:
            parts.append(f"{label}:{'/'.join(str(x) for x in values[:limit])}")
    return "- " + " | ".join(parts)


def _format_named_list(items: list[Any], limit: int = 8) -> str:
    return "；".join(
        f"{x.get('code') or ''} {x.get('name') or ''}".strip()
        for x in items[:limit]
        if isinstance(x, dict)
    )


def _format_package_context(pkg_ctx: dict[str, Any] | None) -> str:
    if not pkg_ctx or not isinstance(pkg_ctx, dict):
        return ""
    lines: list[str] = []
    if industry := str(pkg_ctx.get("industry") or "").strip():
        lines.append(f"所属行业：{industry}")
    if endpoints := [str(e).strip() for e in (pkg_ctx.get("endpoints") or []) if str(e).strip()]:
        lines.append(f"已选终端：{'、'.join(endpoints)}")
    if modules := pkg_ctx.get("modules") or []:
        lines.append(f"业务模块：{'、'.join(str(m) for m in modules[:30])}")
    if reqs := [r for r in (pkg_ctx.get("requirements") or [])[:80] if isinstance(r, dict)]:
        lines.append("已纳入项目需求明细（供规划页面与填充真实行业术语、字段、操作与状态）：")
        lines.extend(_format_req_item(r) for r in reqs)
    if rules_text := _format_named_list(pkg_ctx.get("rules") or [], limit=20):
        lines.append(f"挂载业务规则（RL）：{rules_text}")
    if proc_text := _format_named_list(pkg_ctx.get("processes") or [], limit=20):
        lines.append(f"挂载业务流程（FL）：{proc_text}")
    if docs := [
        str(d.get("name") or "").strip()
        for d in (pkg_ctx.get("documents") or [])[:10]
        if isinstance(d, dict) and d.get("name")
    ]:
        lines.append(f"关联需求文档：{'、'.join(docs)}")
    return "\n".join(lines)


def _plan_instruction(prototype: Prototype, run: PrototypeRun) -> str:
    """为只读规划模式自动注入项目需求与完整结构化资产上下文，减少多余查库回合。"""
    project_brief = str(run.plan.get("prompt") or "").strip()
    pkg_text = _format_package_context(run.plan.get("packageContext"))
    sections = [f"项目名称：{prototype.name}"]
    if project_brief:
        sections.append(f"需求说明：\n{project_brief}")
    if pkg_text:
        sections.append(f"项目结构化资产上下文：\n{pkg_text}")
    return "\n\n".join(sections)


def _generate_instruction(prototype: Prototype, run: PrototypeRun) -> str:
    pages = [str(item) for item in (run.plan.get("approvedPages") or []) if str(item)]
    endpoints = endpoint_core.normalize_endpoints(
        [str(item) for item in (run.plan.get("approvedEndpoints") or []) if str(item)],
        strict=False,
    )
    page_text = "、".join(pages) if pages else "（无）"
    endpoint_text = "、".join(endpoints) if endpoints else "按已确认页面前缀"
    project_brief = str(run.plan.get("prompt") or "").strip()
    pkg_text = _format_package_context(run.plan.get("packageContext"))
    sections = [
        f"项目名称：{prototype.name}",
        f"项目业务需求与页面清单：\n{project_brief}",
    ]
    if pkg_text:
        sections.append(f"项目结构化资产上下文：\n{pkg_text}")
    sections.append(
        f"已确认生成范围（页：{page_text}；端：{endpoint_text}）：\n"
        "共享主题样式、window.ProtoKit 底座与对应端规范将由编排器按页自动注入，"
        "各端页面并发直接调用 write_page 输出，并保持跨页 data-nav 链接与行业数据口径一致。"
    )
    return "\n\n".join(sections)


def build_agent_argv(
    prototype: Prototype, run: PrototypeRun, *, concurrency: int | None = None
) -> list[str]:
    """组装 Node agent 命令行（plan / spec / generate 三种模式）。

    命令行里没有落盘路径：目录由服务端注入的环境变量推导（见 prototype_service.agent_env）。
    """
    base = [
        settings.PROTOTYPE_NODE_BIN,
        str(paths.AGENT_CODE_DIR / "prototype-agent" / "src" / "cli.js"),
        "--python",
        sys.executable,
    ]
    if run.mode == "plan":
        return [
            *base,
            "--agent",
            "prototype-agent",
            "--plan",
            "--thinking",
            ai_config_service.agent_thinking_level("prototype-agent", "medium"),
            _plan_instruction(prototype, run),
        ]
    if run.mode == "spec":
        return [
            *base,
            "--agent",
            "prototype-agent",
            "--approve-plan",
            "--thinking",
            ai_config_service.agent_thinking_level("prototype-agent", "medium"),
            "--spec",
            str(run.plan.get("spec") or ""),
        ]
    endpoints = endpoint_core.normalize_endpoints(
        [str(item) for item in (run.plan.get("approvedEndpoints") or []) if str(item)],
        strict=False,
    )
    pages = [str(item) for item in (run.plan.get("approvedPages") or []) if str(item)]
    locked = [str(item) for item in (prototype.locked_pages or []) if str(item)]
    effective_concurrency = max(1, int(concurrency or default_page_concurrency()))
    # 注意：generate 模式不在此处传全局 --thinking，让各分端智能体
    # （prototype-mobile-agent / prototype-admin-agent / prototype-screen-agent）
    # 独立生效各自的思考强度覆盖设置。
    argv = [
        *base,
        "--approve-plan",
        "--concurrency",
        str(effective_concurrency),
    ]
    if endpoints:
        argv += ["--endpoints", ",".join(endpoints)]
        matched_skills = _skills_for_endpoints(endpoints)
        if matched_skills:
            argv += ["--skill", ",".join(matched_skills)]
    if pages:
        argv += ["--pages", ",".join(pages)]
    if locked:
        argv += ["--locked", ",".join(locked)]
    prompt = _generate_instruction(prototype, run)
    return [*argv, "--name", prototype.name, prompt]
