"""AI 系统级需求装配的阶段 3：AI 提议的层级化 system_features 落地。

从 ai_requirement_service.create_chat_run 拆出（复杂度治理）。
落库顺序、去重口径、字段取值与原实现逐一等价，事务边界仍由
create_chat_run 统一提交。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import Atom, AtomVersion, ProjectRequirement
from app.services.ai_requirement_chat_candidates import (
    CandidateSink,
    _normalize_estimate,
    _normalize_name,
)


def _resolve_requirement_target(
    session: Session, actor: Actor, project_id: str, feat: dict[str, Any]
) -> ProjectRequirement | None:
    """把模型给的 target_code / target_name 对齐到项目里真实存在的需求。"""
    target_code = str(feat.get("target_code") or feat.get("code") or "").strip().upper()
    target_name = str(feat.get("target_name") or feat.get("name") or "").strip()
    rows = session.exec(
        select(ProjectRequirement).where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
        )
    ).all()
    if target_code:
        for row in rows:
            if str(row.code).strip().upper() == target_code:
                return row
    normalized = _normalize_name(target_name)
    if normalized:
        for row in rows:
            if _normalize_name(row.name) == normalized:
                return row
    return None


def _normalize_feature_fields(
    feat: dict[str, Any],
) -> tuple[str, str | None, str | None, str | None, str | None, list[str]]:
    """归一化优先级 / 端 / 角色 / 实现分层 / 所属页面 / 后端依赖。

    取值是否合法由 ai_requirement_guard 预检保证，这里只做大小写与空串归一化。
    """
    priority = str(feat.get("priority") or "").strip().upper()
    feat_terminal = str(feat.get("terminal") or "").strip() or None
    feat_role = str(feat.get("role") or "").strip() or None
    feat_layer = str(feat.get("layer") or "").strip().lower() or None
    feat_page = str(feat.get("page") or feat.get("page_name") or "").strip() or None
    feat_deps = [
        str(item).strip() for item in (feat.get("backend_dependencies") or []) if str(item).strip()
    ]
    return priority, feat_terminal, feat_role, feat_layer, feat_page, feat_deps


def materialize_system_features(
    session: Session,
    actor: Actor,
    project_id: str,
    system_features: list[dict[str, Any]],
    sink: CandidateSink,
) -> None:
    """阶段 3：落地 AI 提议的层级化 system_features（L3 复用或共创）。

    变更目标是否真实存在由调用方预检；这里再查不到就是数据不一致，直接报错。
    """
    for feat in system_features:
        feat_name = str(feat.get("name") or "").strip()
        if not feat_name:
            continue
        mod_l1 = str(feat.get("module_l1") or "核心业务模块").strip()
        mod_l2 = str(feat.get("module_l2") or "").strip()
        atom_code = str(feat.get("atom_code") or "").strip()
        raw_origin = str(feat.get("origin") or "").strip().lower()
        priority, feat_terminal, feat_role, feat_layer, feat_page, feat_deps = (
            _normalize_feature_fields(feat)
        )
        description = str(feat.get("description") or "").strip()
        estimate = _normalize_estimate(feat.get("estimate"))
        raw_acc = feat.get("acceptance")
        feat_acceptance = (
            [str(x).strip() for x in raw_acc if isinstance(x, str) and x.strip()][:4]
            if isinstance(raw_acc, list)
            else []
        )

        change_op = str(feat.get("op") or "add").strip().lower()
        if change_op in ("update", "remove"):
            target = _resolve_requirement_target(session, actor, project_id, feat)
            if target is None:
                raise ValueError(f"项目里找不到要{change_op}的需求：{feat_name}")
            sink.add(
                name=feat_name if change_op == "update" else target.name,
                module_l1=mod_l1,
                module_l2=mod_l2,
                origin=target.origin,
                priority=priority,
                description=description,
                estimate=estimate,
                reason=(
                    f"AI 提议修改已有需求 {target.code}"
                    if change_op == "update"
                    else f"AI 提议移除已有需求 {target.code}"
                ),
                change_type=change_op,
                target_requirement_id=target.id,
                target_code=target.code,
                terminal=feat_terminal,
                role=feat_role,
                layer=feat_layer,
                page_name=feat_page,
                backend_dependencies=feat_deps,
                acceptance=feat_acceptance,
            )
            continue

        atom_obj: Atom | None = None
        ver_obj: AtomVersion | None = None
        if atom_code:
            atom_obj = session.exec(
                select(Atom).where(
                    Atom.tenant_id == actor.tenant_id,
                    col(Atom.code) == atom_code,
                    col(Atom.status) == "published",
                )
            ).first()
            if atom_obj and atom_obj.current_version_id:
                ver_obj = session.get(AtomVersion, atom_obj.current_version_id)

        origin = (
            raw_origin
            if raw_origin in ("reuse", "variant", "greenfield")
            else ("reuse" if atom_obj is not None else "greenfield")
        )
        if atom_obj is None:
            origin = "greenfield"

        sink.add(
            name=feat_name,
            module_l1=mod_l1,
            module_l2=mod_l2,
            origin=origin,
            priority=priority,
            description=description,
            estimate=estimate,
            atom=atom_obj,
            version=ver_obj,
            reason=f"命中标准功能 {atom_code}" if atom_obj else "AI 系统级共创功能",
            terminal=feat_terminal,
            role=feat_role,
            layer=feat_layer,
            page_name=feat_page,
            backend_dependencies=feat_deps,
            acceptance=feat_acceptance,
        )
