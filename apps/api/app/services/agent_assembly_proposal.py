from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomCapabilityBinding,
    AtomFamily,
    AtomVersion,
    CapabilityTemplate,
)
from app.schemas.capability import AssemblyRunCreate
from app.services import process_service, project_service
from app.services.agent_assembly_intent import (
    _extract_constraints,
    _intent_from_text,
    _missing_slots,
    _resolve_usage_module,
)
from app.services.agent_assembly_review import candidate_dict
from app.services.agent_assembly_runs import _run_dict, get_run
from app.services.capability_proposals import search_capabilities
from app.services.rule_service_bindings import rules_for_target


def _find_atom_for_candidate(
    session: Session,
    tenant_id: str,
    template: CapabilityTemplate,
    object_type: str,
) -> tuple[Atom | None, AtomVersion | None, float]:
    bindings = session.exec(
        select(AtomCapabilityBinding)
        .where(
            AtomCapabilityBinding.tenant_id == tenant_id,
            AtomCapabilityBinding.template_id == template.id,
            AtomCapabilityBinding.object_type == object_type,
            col(AtomCapabilityBinding.status).in_(["proposed", "active"]),
        )
        .order_by(
            col(AtomCapabilityBinding.is_primary).desc(),
            col(AtomCapabilityBinding.confidence).desc(),
        )
    ).all()
    for binding in bindings:
        atom = session.get(Atom, binding.atom_id)
        if atom is None or atom.tenant_id != tenant_id or not atom.current_version_id:
            continue
        version = session.get(AtomVersion, atom.current_version_id)
        if version is None or version.tenant_id != tenant_id:
            continue
        # Aliases are broad navigation words; they must not alone justify
        # linking an unrelated legacy atom to a different business object.
        haystack = " ".join([atom.name, atom.code, version.statement])
        if object_type and object_type not in haystack:
            # A tenant binding by object_type alone can point at an unrelated
            # legacy atom; do not silently turn that into a requirement.
            continue
        return atom, version, binding.confidence
    return None, None, 0.0


def _rule_refs(
    session: Session, tenant_id: str, template: CapabilityTemplate, module_id: str | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rules = rules_for_target(
        session,
        tenant_id,
        target_type="capability_template",
        target_id=template.id,
        module_id=module_id,
    )
    rule_refs = [
        {
            "rule_id": row["rule_id"],
            "code": row["code"],
            "name": row["name"],
            "rule_type": row["rule_type"],
            "rule_version_id": row["rule_version_id"],
            "semver": row["semver"],
            "severity": row["severity"],
            "statement": row["statement"],
            "required": row["required"],
            "source": row["source"],
        }
        for row in rules
    ]
    processes = process_service.processes_for_template(
        session, tenant_id, template.id, module_id=module_id
    )
    process_refs = [
        {
            "process_id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "process_version_id": row["current_version_id"],
            "version": row["version"],
            "step_count": len(row.get("steps") or []),
        }
        for row in processes
    ]
    return rule_refs, process_refs


def _assert_idempotent_request(
    existing: AgentAssemblyRun,
    actor: Actor,
    payload: AssemblyRunCreate,
    requested_intent: dict[str, Any],
) -> None:
    if (
        existing.actor_id != actor.user_id
        or existing.project_id != payload.project_id
        or existing.input_text != payload.text
    ):
        raise conflict(
            "IDEMPOTENCY_KEY_CONFLICT",
            "Idempotency key was already used for a different request",
        )
    if existing.request_intent_known:
        if existing.request_intent != requested_intent:
            raise conflict(
                "IDEMPOTENCY_KEY_CONFLICT",
                "Idempotency key was already used for a different request",
            )
        return
    # Legacy rows predate request_intent. For a text-only retry, the only
    # compatibility we allow is a change confined to supplementable slots
    # (fields/columns/permissions/rules/terminal/role/constraints). The
    # business action and object must still match; a create -> notify change is
    # not a slot supplement and must remain a conflict.
    legacy_intent = existing.request_intent or existing.intent
    if payload.intent is None:
        if (
            legacy_intent.get("action"),
            legacy_intent.get("object"),
        ) != (requested_intent.get("action"), requested_intent.get("object")):
            raise conflict(
                "IDEMPOTENCY_KEY_CONFLICT",
                "Legacy request action/object differs from the original request",
            )
        # module is top-level intent evidence and is never written by the old
        # slot-supplement path; a missing or changed module is a real request
        # difference, not a supplementable slot.
        if legacy_intent.get("module") != requested_intent.get("module"):
            raise conflict(
                "IDEMPOTENCY_KEY_CONFLICT",
                "Legacy request module differs from the original request",
            )
        return
    # Explicit intent retries can only be trusted when they equal the stored
    # evidence; otherwise the original explicit payload is unknown.
    if legacy_intent != requested_intent:
        raise conflict(
            "IDEMPOTENCY_KEY_CONFLICT",
            "Original explicit intent is unavailable for this legacy request",
        )


def propose_candidates_for_intent(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    intent: dict[str, Any],
) -> list[AgentAssemblyCandidate]:
    """Turn one structured intent into reviewable candidates.

    Used by both the deterministic text path and the Pi conversation path.
    The model never writes requirements directly; this server-side function
    resolves templates/atoms and enforces missing-slot review.
    """
    search = search_capabilities(
        session,
        actor.tenant_id,
        module=intent.get("module"),
        action=intent.get("action"),
        object_value=intent.get("object"),
        terminal=intent.get("terminal"),
        role=intent.get("role"),
        config=intent.get("config") or {},
        limit=5,
    )
    if not search:
        return []
    object_type = str(intent.get("object") or "")
    created: list[AgentAssemblyCandidate] = []
    for selected in search[:3]:
        template = session.get(CapabilityTemplate, selected["template_id"])
        if template is None or template.tenant_id != actor.tenant_id:
            continue
        config = {**(template.default_config or {}), **(intent.get("config") or {})}
        config["object"] = object_type
        atom, version, binding_confidence = _find_atom_for_candidate(
            session, actor.tenant_id, template, object_type
        )
        module_id, module_name = _resolve_usage_module(
            session,
            actor.tenant_id,
            intent.get("module"),
            fallback=atom.module_id if atom else None,
        )
        rule_refs, process_refs = _rule_refs(session, actor.tenant_id, template, module_id)
        missing = _missing_slots(template, intent, config, rule_refs)
        if atom is None:
            missing.append("atom_instance")
        status = "review_required" if missing else "pending_review"
        confidence = round(
            min(
                1.0,
                selected["score"] * 0.65
                + binding_confidence * 0.25
                + (0.1 if not missing else 0.0),
            ),
            3,
        )
        reasons = list(selected["reasons"])
        if atom is not None:
            reasons.append(f"原子匹配 {atom.code} / {atom.name}")
        else:
            reasons.append("未找到对象完全匹配的原子实例")
        if module_name and atom is not None and atom.module_id != module_id:
            home = session.get(AtomFamily, atom.module_id) if atom.module_id else None
            reasons.append(
                f"使用侧模块 {module_name}（归属域 {home.name if home else '未归属'}，"
                "归属不限制引用）"
            )
        if rule_refs:
            reasons.append(f"加载规则 {len(rule_refs)} 条")
        if process_refs:
            reasons.append(f"加载流程 {len(process_refs)} 条")
        if missing:
            reasons.extend(f"待补: {item}" for item in missing)
        alternatives = [
            {
                "template_id": item["template_id"],
                "template_code": item["code"],
                "template_name": item["name"],
                "score": item["score"],
            }
            for item in search
            if item["template_id"] != template.id
        ][:3]
        candidate = AgentAssemblyCandidate(
            tenant_id=actor.tenant_id,
            run_id=run.id,
            template_id=template.id,
            template_version_id=template.current_version_id,
            template_version=template.version,
            atom_id=atom.id if atom else None,
            atom_version_id=version.id if version else None,
            module_id=module_id,
            object_type=object_type,
            object_label=object_type,
            proposed_config=config,
            rule_refs=rule_refs,
            process_refs=process_refs,
            missing_slots=missing,
            reasons=reasons,
            alternatives=alternatives,
            confidence=confidence,
            score=selected["score"],
            status=status,
        )
        session.add(candidate)
        created.append(candidate)
    return created


def replay_for_key(session: Session, tenant_id: str, key: str) -> AgentAssemblyRun | None:
    lock_key = f"{tenant_id}:{key}"
    session.exec(select(func.pg_advisory_xact_lock(func.hashtext(lock_key)))).one()
    return session.exec(
        select(AgentAssemblyRun).where(
            AgentAssemblyRun.tenant_id == tenant_id, AgentAssemblyRun.idempotency_key == key
        )
    ).first()


def create_run_and_propose(
    session: Session, actor: Actor, payload: AssemblyRunCreate
) -> dict[str, Any]:
    if payload.project_id:
        project_service.require_project_access(session, payload.project_id, actor)
    requested_intent = (
        payload.intent.model_dump() if payload.intent else _intent_from_text(payload.text)
    )
    if payload.intent is not None and payload.text:
        constraints = _extract_constraints(payload.text)
        if constraints:
            requested_intent.setdefault("config", {})
            requested_intent["config"].setdefault("constraints", constraints)
    if payload.idempotency_key:
        # Serialize concurrent retries of the same key. The advisory lock is
        # transaction-scoped, so it is released on success or rollback.
        existing = replay_for_key(session, actor.tenant_id, payload.idempotency_key)
        if existing is not None:
            _assert_idempotent_request(existing, actor, payload, requested_intent)
            return get_run(session, actor, existing.id)
    project_service.ensure_editable(session, payload.project_id, actor.tenant_id)
    intent = requested_intent
    run = AgentAssemblyRun(
        tenant_id=actor.tenant_id,
        project_id=payload.project_id,
        actor_id=actor.user_id,
        idempotency_key=payload.idempotency_key,
        input_text=payload.text,
        intent=intent,
        request_intent=requested_intent,
        request_intent_known=True,
        status="proposing",
    )
    session.add(run)
    session.flush()

    created = propose_candidates_for_intent(session, actor, run, intent)
    if not created:
        run.status = "review_required"
        run.error = "No capability template matched"
        session.add(run)
        session.commit()
        return {"run": _run_dict(run), "candidates": []}
    run.status = (
        "review_required"
        if any(candidate.status == "review_required" for candidate in created)
        else "pending_review"
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return {
        "run": _run_dict(run),
        "candidates": [
            candidate_dict(
                candidate,
                template=session.get(CapabilityTemplate, candidate.template_id),
                atom=session.get(Atom, candidate.atom_id) if candidate.atom_id else None,
                version=(
                    session.get(AtomVersion, candidate.atom_version_id)
                    if candidate.atom_version_id
                    else None
                ),
            )
            for candidate in created
        ],
    }
