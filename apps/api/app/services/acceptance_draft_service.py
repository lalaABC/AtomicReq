"""为项目需求按条起草贴合具体业务、严格不增范围的可观察验收标准。"""

from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.models import ProjectRequirement
from app.services import project_service

_NOISE_PREFIX_RE = re.compile(r"^【[^】]{1,40}】\s*")
_SENTENCE_SPLIT_RE = re.compile(r"[。\n；;]+")


def _clean_core_sentence(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    for line in _SENTENCE_SPLIT_RE.split(text):
        cleaned = _NOISE_PREFIX_RE.sub("", line.strip()).strip("，,、：: ")
        if len(cleaned) >= 4:
            return cleaned[:72]
    return ""


def _draft_one(
    req: ProjectRequirement,
    default_endpoint: str,
) -> str:
    carrier = (req.terminal or "").strip() or default_endpoint or "目标端"
    role = (req.role or "").strip() or "用户"
    page = (req.page_name or "").strip()
    layer = (req.layer or "").strip().lower()
    core = _clean_core_sentence(req.description)
    name = req.name.strip()

    if layer == "backend":
        detail = core or f"完成「{name}」约定处理逻辑"
        return (
            f"在{carrier}触发「{name}」后，系统按约定{detail}，"
            "结果准确落库或返回明确状态提示，无报错丢数即视为验收通过。"
        )

    entry = f"{carrier}「{page}」" if page else carrier
    if core:
        return (
            f"由{role}打开{entry}操作「{name}」：{core}，"
            "界面展示完整无错位、交互正常响应且无报错即视为验收通过。"
        )
    return (
        f"由{role}打开{entry}核对「{name}」："
        "按客户上线前确认口径完整展示与交互，主流设备无白屏报错即视为验收通过。"
    )


def draft_acceptance_for_requirements(
    session: Session,
    actor: Actor,
    project_id: str,
    requirement_ids: list[str] | None = None,
) -> dict[str, Any]:
    """为指定（或当前项目全部已纳入）需求按条生成专属、不增范围的验收草稿。"""
    project = project_service.require_project_access(session, project_id, actor)
    endpoints = [str(e).strip() for e in (project.endpoints or []) if str(e).strip()]
    default_endpoint = " / ".join(endpoints[:2]) if endpoints else ""

    rows = list(
        session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.tenant_id == actor.tenant_id,
                ProjectRequirement.project_id == project.id,
                ProjectRequirement.status == "included",
            )
        ).all()
    )
    wanted = {str(rid).strip() for rid in (requirement_ids or []) if str(rid).strip()}
    if wanted:
        rows = [row for row in rows if row.id in wanted]

    drafts: dict[str, str] = {}
    for row in rows:
        drafts[row.id] = _draft_one(row, default_endpoint)
    return {"drafts": drafts}
