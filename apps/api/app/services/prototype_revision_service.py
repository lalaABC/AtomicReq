"""原型单页 AI 局部修订与表单字段反写需求清单服务。"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.actor import Actor
from app.core.config import settings
from app.core.errors import bad_request, not_found
from app.models import ProjectRequirement, Prototype
from app.prototype import page_renderer, paths
from app.prototype.core import project_config
from app.services import (
    ai_concurrency,
    ai_config_service,
    audit_service,
    project_service,
    prototype_annotation_service,
    prototype_service,
)

logger = logging.getLogger(__name__)

REVISE_TIMEOUT_SECONDS = 120
_REVISE_RESULT_MARKER = "@@REVISE_RESULT@@"
_RUN_TRACE_MARKER = "@@RUN_TRACE@@"
_SKILLS_LOADED_MARKER = "@@SKILLS_LOADED@@"


def _ensure_model_ready(agent_id: str = "prototype-agent") -> None:
    available, reason = ai_config_service.model_available(agent_id=agent_id)
    if not available:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": reason},
        )


def _locate_page_file(prototype: Prototype, page_id: str) -> tuple[dict[str, Any], Path]:
    base_dir = prototype_service.dir_for(prototype)
    config = project_config.parse_config_js(base_dir / project_config.CONFIG_NAME)
    for _mod, _mtype, route in project_config.iter_pages(config):
        if str(route.get("id") or "") == page_id:
            rel = project_config.page_filename(route)
            target = (base_dir / "pages" / rel).resolve()
            pages_root = (base_dir / "pages").resolve()
            if target.is_relative_to(pages_root) and target.is_file():
                return route, target
            raise bad_request("PAGE_FILE_MISSING", f"页面 {page_id} 对应的 HTML 文件不存在")
    raise not_found("prototype_page", page_id)


def _skill_for_page(page_id: str, channel: str) -> str:
    ch = channel.lower()
    prefix = page_id[:1].upper()
    if ch == "mobile" or prefix == "M":
        return "ui-mobile"
    if ch == "screen" or prefix == "C":
        return "ui-screen"
    if prefix == "T":
        return "ui-kiosk"
    return "ui-admin"


def _try_parse_marker(line: str, marker: str) -> dict[str, Any] | None:
    if not line.startswith(marker):
        return None
    try:
        parsed = json.loads(line[len(marker) :])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _parse_revise_stdout(stdout: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    result_data: dict[str, Any] | None = None
    trace: dict[str, Any] = {
        "skillsAvailable": [],
        "customSkillsInjected": [],
        "skillsRead": [],
        "toolCalls": [],
    }
    for raw in stdout.splitlines():
        line = raw.strip()
        if parsed := _try_parse_marker(line, _REVISE_RESULT_MARKER):
            result_data = parsed
        elif parsed := _try_parse_marker(line, _SKILLS_LOADED_MARKER):
            trace["skillsAvailable"] = parsed.get("available") or []
            trace["customSkillsInjected"] = parsed.get("custom") or []
        elif parsed := _try_parse_marker(line, _RUN_TRACE_MARKER):
            trace["toolCalls"].append(parsed)
            skill_path = str(parsed.get("skillPath") or "").strip()
            if skill_path and skill_path not in trace["skillsRead"]:
                trace["skillsRead"].append(skill_path)
    return result_data, trace


def invoke_agent_revise(
    prototype: Prototype,
    *,
    page_id: str,
    channel: str,
    instruction: str,
    selector: str = "",
    annotations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """调用 Node prototype-agent 的 `--revise` 模式精准修改单页 HTML。"""
    skill = _skill_for_page(page_id, channel)
    agent_id = page_renderer.agent_id_for_channel(page_id, channel)
    prompt_lines = [f"修改意见：{instruction.strip()}"]
    if selector.strip():
        prompt_lines.append(f"目标定位选择器：{selector.strip()}")
    if annotations:
        note_lines = [
            f"- [{item.get('selector') or '整页'}] {item.get('note') or ''}"
            for item in annotations[:8]
            if item.get("note")
        ]
        if note_lines:
            prompt_lines.append("关联画布批注：\n" + "\n".join(note_lines))

    argv = [
        settings.PROTOTYPE_NODE_BIN,
        str(paths.AGENT_CODE_DIR / "prototype-agent" / "src" / "cli.js"),
        "--python",
        sys.executable,
        "--agent",
        agent_id,
        "--approve-plan",
        "--revise",
        page_id,
        "--skill",
        skill,
        "--name",
        prototype.name,
        "--thinking",
        ai_config_service.agent_thinking_level(agent_id, "low"),
    ]
    if selector.strip():
        argv += ["--selector", selector.strip()]
    argv.append("\n".join(prompt_lines))

    try:
        with ai_concurrency.sync_agent_slot():
            completed = subprocess.run(
                argv,
                cwd=str(paths.AGENT_CODE_DIR),
                env=prototype_service.agent_env(prototype),
                capture_output=True,
                text=True,
                timeout=REVISE_TIMEOUT_SECONDS,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        logger.warning("单页原型修订超时 prototype=%s page=%s", prototype.id, page_id)
        raise bad_request("REVISE_TIMEOUT", "单页 AI 局部修订超时，请缩小改动范围后重试") from exc
    except OSError as exc:
        logger.warning("单页原型修订子进程启动失败: %s", exc)
        raise bad_request("REVISE_FAILED", "原型修订引擎暂时不可用，请稍后重试") from exc

    result_data, trace = _parse_revise_stdout(completed.stdout or "")
    if completed.returncode != 0 or result_data is None:
        logger.warning(
            "单页原型修订失败 prototype=%s page=%s code=%s stderr=%s",
            prototype.id,
            page_id,
            completed.returncode,
            (completed.stderr or "")[:500],
        )
        raise bad_request("REVISE_FAILED", "AI 局部修订未能应用改动，请调整修改描述后重试")
    result_data["trace"] = trace
    return result_data


def revise_page(
    session: Session, actor: Actor, prototype: Prototype, payload: Any
) -> dict[str, Any]:
    """根据自然语言修改意见或画布批注，调用 AI 读取并精准更新目标页 HTML。"""
    prototype_service.ensure_pages_unlocked(prototype, [payload.pageId])
    route, _target = _locate_page_file(prototype, payload.pageId)
    channel = project_config.page_channel(None, route)
    _ensure_model_ready(page_renderer.agent_id_for_channel(payload.pageId, channel))

    page_annotations = prototype_annotation_service.list_annotations(
        session, prototype, page_id=payload.pageId
    )
    open_notes = [item for item in page_annotations if item.get("status") != "resolved"]
    result = invoke_agent_revise(
        prototype,
        page_id=payload.pageId,
        channel=channel,
        instruction=payload.instruction,
        selector=payload.selector or "",
        annotations=open_notes,
    )
    if payload.annotationIds:
        prototype_annotation_service.mark_resolved(session, prototype, payload.annotationIds)
    prototype_service.refresh_stats(session, prototype)
    audit_service.record(
        session,
        actor,
        object_type="prototype",
        object_id=prototype.id,
        action="revised",
        after={
            "pageId": payload.pageId,
            "scope": payload.scope,
            "changed": bool(result.get("changed")),
        },
    )
    session.commit()
    return result


def _upsert_field_rule(
    row: ProjectRequirement,
    *,
    prototype_id: str,
    page_id: str,
    field_name: str,
    description: str,
) -> int:
    existing_rules = list(row.project_rules or [])
    current_entry: dict[str, Any] | None = None
    kept_rules: list[Any] = []
    for rule in existing_rules:
        if (
            isinstance(rule, dict)
            and rule.get("prototype_id") == prototype_id
            and rule.get("page_id") == page_id
            and rule.get("kind") == "prototype_fields"
        ):
            current_entry = rule
        else:
            kept_rules.append(rule)

    fields_map: dict[str, str] = {}
    if current_entry:
        for item in current_entry.get("constraints") or []:
            if isinstance(item, str) and "：" in item:
                k, v = item.split("：", 1)
                fields_map[k.strip()] = v.strip()
        for name in current_entry.get("fields") or []:
            if isinstance(name, str) and name.strip() and name.strip() not in fields_map:
                fields_map[name.strip()] = "必填"

    fields_map[field_name] = description
    revision = int((current_entry or {}).get("revision") or 1) + 1
    kept_rules.append(
        {
            "kind": "prototype_fields",
            "prototype_id": prototype_id,
            "page_id": page_id,
            "revision": revision,
            "fields": list(fields_map.keys()),
            "constraints": [f"{k}：{v}" for k, v in fields_map.items()],
        }
    )
    row.project_rules = kept_rules
    return revision


def revise_form_field(
    session: Session, actor: Actor, prototype: Prototype, page_id: str, payload: Any
) -> dict[str, Any]:
    """事务内反写需求清单字段规则，并即时调用单页 AI 修订把新字段画进当前页 HTML。"""
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype_service.ensure_pages_unlocked(prototype, [page_id])

    row = session.get(ProjectRequirement, payload.requirement_id)
    if (
        not row
        or row.project_id != prototype.project_id
        or row.tenant_id != actor.tenant_id
        or row.status != "included"
    ):
        raise not_found("project_requirement", payload.requirement_id)

    route, page_file = _locate_page_file(prototype, page_id)
    channel = project_config.page_channel(None, route)
    _ensure_model_ready(page_renderer.agent_id_for_channel(page_id, channel))
    original_html = page_file.read_bytes()

    field = payload.name.strip()
    note = payload.description.strip()
    requirement_label = "必填" if payload.required else "选填"
    description = f"{requirement_label}，{note}" if note else requirement_label
    revision = _upsert_field_rule(
        row, prototype_id=prototype.id, page_id=page_id, field_name=field, description=description
    )
    session.add(row)
    session.flush()

    instruction = (
        f"请在当前页面的表单或录入区域新增/更新字段「{field}」（要求：{description}）。"
        f"需渲染清晰的字段标签、对应输入/选择控件、必填星号或选填提示及校验属性，"
        "保持页面其余区块布局与风格完全不变。"
    )
    try:
        invoke_agent_revise(
            prototype,
            page_id=page_id,
            channel=channel,
            instruction=instruction,
        )
        audit_service.record(
            session,
            actor,
            object_type="prototype",
            object_id=prototype.id,
            action="field_revised",
            after={
                "requirement_id": row.id,
                "page_id": page_id,
                "revision": revision,
                "field": field,
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        page_file.write_bytes(original_html)
        raise

    return {"page_id": page_id, "revision": revision, "requirement_id": row.id}
