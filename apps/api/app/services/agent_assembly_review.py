from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import bad_request
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomFamily,
    AtomVersion,
    CapabilityTemplate,
)
from app.schemas.atom import ProjectRequirementCreate


def apply_slot_value(intent: dict[str, Any], config: dict[str, Any], slot: str, raw: str) -> None:
    value = raw.strip()
    if not value:
        return
    if slot.startswith("config:"):
        key = slot.split(":", 1)[1]
        config[key] = (
            [part.strip() for part in value.replace("，", ",").split(",") if part.strip()]
            if key in {"fields", "columns"}
            else value
        )
    elif slot == "permission":
        intent["permissions"] = _split_slot_list(value)
    elif slot.startswith("rule:"):
        intent["rules"] = _split_slot_list(value)
    elif slot in {"terminal", "role"}:
        intent[slot] = value
    elif slot == "atom_instance":
        raise bad_request(
            "ATOM_INSTANCE_REQUIRED",
            "当前资产库没有匹配原子，请先在原子库新建或绑定原子",
        )
    else:
        config[slot] = value


def _split_slot_list(value: str) -> list[str]:
    return [part.strip() for part in value.replace("，", ",").split(",") if part.strip()]


def build_requirement_payload(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    candidate: AgentAssemblyCandidate,
    payload: Any,
    confirmation: dict[str, Any],
    atom: Atom | None,
) -> ProjectRequirementCreate:
    config = candidate.proposed_config if isinstance(candidate.proposed_config, dict) else {}
    common = {
        "role": config.get("role") or (run.intent or {}).get("role"),
        "terminal": config.get("terminal") or (run.intent or {}).get("terminal"),
        "layer": config.get("layer"),
        "page_name": config.get("page_name"),
        "backend_dependencies": list(config.get("backend_dependencies") or []),
        "acceptance_overrides": list(config.get("acceptance") or []),
        "project_rules": [confirmation, *(candidate.rule_refs or [])],
        "capability_template_id": candidate.template_id,
        "capability_template_version_id": candidate.template_version_id,
        "module_id": candidate.module_id,
        "assembly_run_id": run.id,
        "assembly_candidate_id": candidate.id,
        "process_refs": candidate.process_refs,
        "source": "agent",
    }
    if candidate.atom_version_id is not None:
        return ProjectRequirementCreate(
            code=(payload.code or f"ASM-{candidate.id[-8:].upper()}").upper(),
            name=payload.name or (atom.name if atom else candidate.object_type),
            origin="reuse",
            atom_version_id=candidate.atom_version_id,
            variant_config=config.get("variant_config", {}),
            priority=payload.priority,
            **common,
        )
    template = (
        session.get(CapabilityTemplate, candidate.template_id) if candidate.template_id else None
    )
    usage_module = session.get(AtomFamily, candidate.module_id) if candidate.module_id else None
    module_path = str(config.get("module_path") or "").strip()
    custom_module_path = module_path or (
        (usage_module.path or usage_module.name)
        if usage_module is not None and usage_module.tenant_id == actor.tenant_id
        else ((template.module_path if template else None) or "库外共创 / 待归类")
    )
    object_label = (candidate.object_label or candidate.object_type or "").strip()
    name = str(config.get("name") or "").strip() or (
        f"{object_label} · {template.name}"
        if object_label and template is not None
        else (object_label or (template.name if template else "库外共创功能"))
    )
    estimate = _template_estimate(config, template)
    priority = str(config.get("priority") or "").strip().upper()
    return ProjectRequirementCreate(
        code=payload.code.upper() if payload.code else None,
        name=payload.name or name,
        origin="greenfield",
        atom_version_id=None,
        custom_module_path=custom_module_path,
        description=str(config.get("description") or "").strip()
        or (run.input_text or "").strip()
        or (template.description if template else None),
        estimate=estimate or None,
        variant_config={},
        priority=payload.priority or (priority if priority in ("P0", "P1", "P2") else "P1"),
        **common,
    )


def _template_estimate(
    config: dict[str, Any], template: CapabilityTemplate | None
) -> dict[str, float]:
    configured = config.get("estimate") if isinstance(config.get("estimate"), dict) else None
    # 系统级兜底模板 CAP-SYS-FEATURE 不自带假工时；共创功能留空等审查后统一评估。
    model = (
        (template.estimate_model or {})
        if template is not None and template.code != "CAP-SYS-FEATURE"
        else {}
    )
    base = (
        configured
        if configured is not None
        else (model.get("base") if isinstance(model.get("base"), dict) else model)
    )
    return {
        role: float(value)
        for role in ("product", "design", "frontend", "backend", "test")
        if isinstance(value := base.get(role) if isinstance(base, dict) else None, (int, float))
        and not isinstance(value, bool)
        and value >= 0
    }


def candidate_dict(
    candidate: AgentAssemblyCandidate,
    *,
    template: CapabilityTemplate | None = None,
    atom: Atom | None = None,
    version: AtomVersion | None = None,
) -> dict[str, Any]:
    cfg = candidate.proposed_config if isinstance(candidate.proposed_config, dict) else {}
    module_path = (
        str(cfg.get("module_path") or "").strip()
        or (atom.module_path if atom else None)
        or (template.module_path if template else None)
        or "核心业务模块"
    )
    parts = [p.strip() for p in module_path.split("/") if p.strip()]
    module_l1 = str(cfg.get("module_l1") or (parts[0] if parts else "核心业务模块")).strip()
    module_l2 = str(cfg.get("module_l2") or (parts[1] if len(parts) > 1 else "")).strip()
    est = cfg.get("estimate") if isinstance(cfg.get("estimate"), dict) else None
    if est is None and version is not None and isinstance(version.estimate, dict):
        est = version.estimate
    est_total = cfg.get("estimate_total")
    if not isinstance(est_total, (int, float)):
        est_total = round(
            sum(
                float(v)
                for v in (est or {}).values()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            ),
            2,
        )
    origin = str(cfg.get("origin") or ("reuse" if candidate.atom_version_id else "greenfield"))
    return {
        "id": candidate.id,
        "run_id": candidate.run_id,
        "template_id": candidate.template_id,
        "template_code": template.code if template else None,
        "template_name": template.name if template else None,
        "template_version_id": candidate.template_version_id,
        "template_version": candidate.template_version,
        "atom_id": candidate.atom_id,
        "atom_code": atom.code if atom else None,
        "atom_name": atom.name if atom else (str(cfg.get("name") or "") or None),
        "atom_version_id": candidate.atom_version_id,
        "semver": version.semver if version else None,
        "module_id": candidate.module_id,
        "module_path": module_path,
        "module_l1": module_l1,
        "module_l2": module_l2,
        "origin": origin,
        "priority": str(cfg.get("priority") or "P1"),
        "description": str(cfg.get("description") or "") or None,
        "estimate_total": est_total,
        "change_type": str(cfg.get("change_type") or "add"),
        "target_requirement_id": cfg.get("target_requirement_id"),
        "target_code": cfg.get("target_code"),
        "object_type": candidate.object_type,
        "object_label": candidate.object_label,
        "proposed_config": candidate.proposed_config,
        "rule_refs": candidate.rule_refs,
        "process_refs": candidate.process_refs,
        "missing_slots": candidate.missing_slots,
        "reasons": candidate.reasons,
        "alternatives": candidate.alternatives,
        "confidence": candidate.confidence,
        "score": candidate.score,
        "status": candidate.status,
        "review_note": candidate.review_note,
        "created_at": candidate.created_at.isoformat() if candidate.created_at else None,
    }
