"""AI 系统级需求装配的候选收集器与四个候选来源阶段。

从 ai_requirement_service.create_chat_run 拆出（复杂度治理）：
- CandidateSink：跨轮/同轮去重的候选收集器（原 _add_hierarchical_candidate 闭包）；
- expand_matched_solutions / expand_matched_modules /
  materialize_system_features / collect_intent_candidates：四个候选来源阶段。
落库顺序、去重口径、字段取值与原实现逐一等价，事务边界仍由
create_chat_run 统一提交。
"""

from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomVersion,
    CapabilityTemplate,
)
from app.services.agent_assembly_proposal import propose_candidates_for_intent
from app.services.asset_hierarchy_service_solutions import get_industry_solution
from app.services.asset_hierarchy_service_variants import get_module_variant
from app.services.common import round_hours

_NAME_NOISE_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def _normalize_name(value: Any) -> str:
    """需求名去重键：忽略空白、标点与大小写。"""
    return _NAME_NOISE_RE.sub("", str(value or "")).lower()


def _fallback_template(session: Session, actor: Actor) -> CapabilityTemplate:
    existing = session.exec(
        select(CapabilityTemplate)
        .where(CapabilityTemplate.tenant_id == actor.tenant_id)
        .order_by(col(CapabilityTemplate.created_at))
    ).first()
    if existing is not None:
        return existing
    created = CapabilityTemplate(
        tenant_id=actor.tenant_id,
        code="CAP-SYS-FEATURE",
        name="系统级装配功能",
        action_key="assemble",
        module_path="系统装配",
        description="系统级 AI 需求装配通用能力模板",
        default_config={},
        estimate_model={
            "base": {"product": 2, "design": 2, "frontend": 4, "backend": 4, "test": 2}
        },
    )
    session.add(created)
    session.flush()
    return created


def _normalize_estimate(raw: Any) -> dict[str, float]:
    """仅当调用方明确给出有效正工时时清洗返回；缺失或为 0 时留空（待审查评估）。"""
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, float] = {}
    for role in ("product", "design", "frontend", "backend", "test"):
        val = raw.get(role)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
            cleaned[role] = round_hours(float(val))
        else:
            cleaned[role] = 0.0
    if sum(cleaned.values()) <= 0:
        return {}
    return cleaned


class CandidateSink:
    """create_chat_run 的候选收集器：跨轮与同轮去重、模板兜底缓存。

    existing_codes / existing_names 传入后被就地维护（与原闭包一致）：
    add 类候选落库后即视为"已在范围内"，本轮后续条目不再重复提议。
    """

    def __init__(
        self,
        session: Session,
        actor: Actor,
        run: AgentAssemblyRun,
        existing_codes: set[str],
        existing_names: set[str],
    ) -> None:
        self.session = session
        self.actor = actor
        self.run = run
        self.existing_codes = existing_codes
        self.existing_names = existing_names
        self.seen_names: set[str] = set()
        self.created: list[AgentAssemblyCandidate] = []
        self.seen: set[tuple[Any, ...]] = set()
        self._fallback_tpl: CapabilityTemplate | None = None

    def _get_fallback_tpl(self) -> CapabilityTemplate:
        if self._fallback_tpl is None:
            self._fallback_tpl = _fallback_template(self.session, self.actor)
        return self._fallback_tpl

    def add(
        self,
        *,
        name: str,
        module_l1: str,
        module_l2: str,
        origin: str,
        priority: str,
        description: str,
        estimate: dict[str, float],
        atom: Atom | None = None,
        version: AtomVersion | None = None,
        reason: str = "AI 系统级装配",
        change_type: str = "add",
        target_requirement_id: str | None = None,
        target_code: str | None = None,
        terminal: str | None = None,
        role: str | None = None,
        layer: str | None = None,
        page_name: str | None = None,
        backend_dependencies: list[str] | None = None,
        acceptance: list[str] | None = None,
    ) -> None:
        session = self.session
        actor = self.actor
        run = self.run
        created = self.created
        seen = self.seen
        seen_names = self.seen_names
        existing_codes = self.existing_codes
        existing_names = self.existing_names
        if len(created) >= 25:
            return
        clean_name = name.strip()
        if not clean_name or clean_name in seen_names:
            return
        atom_code_value = (atom.code if atom is not None else "") or ""
        if change_type == "add":
            # 跨轮去重：已纳入需求与未采纳候选里已有的功能，本轮不再重复提议。
            if atom_code_value and atom_code_value.strip().upper() in existing_codes:
                return
            if _normalize_name(clean_name) in existing_names:
                return
        tpl = self._get_fallback_tpl()
        obj_type = (
            clean_name[:120]
            if change_type == "add"
            else f"{change_type}:{target_requirement_id or clean_name}"[:120]
        )
        key = (tpl.id, version.id if version else None, obj_type)
        if key in seen:
            return
        seen.add(key)
        seen_names.add(clean_name)
        if change_type == "add":
            existing_names.add(_normalize_name(clean_name))
            if atom_code_value:
                existing_codes.add(atom_code_value.strip().upper())

        module_path = f"{module_l1} / {module_l2}" if module_l2 else module_l1
        est_map = (
            version.estimate
            if (version is not None and isinstance(version.estimate, dict) and origin == "reuse")
            else estimate
        )
        est_total = round_hours(
            sum(
                float(v)
                for v in (est_map or {}).values()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            )
        )
        cand = AgentAssemblyCandidate(
            tenant_id=actor.tenant_id,
            run_id=run.id,
            template_id=tpl.id,
            template_version_id=tpl.current_version_id,
            template_version="1.0.0",
            atom_id=atom.id if atom else None,
            atom_version_id=version.id if version else None,
            module_id=atom.module_id if atom else None,
            object_type=obj_type,
            object_label=clean_name,
            proposed_config={
                "name": clean_name,
                "module_l1": module_l1,
                "module_l2": module_l2,
                "module_path": module_path,
                "origin": origin,
                "priority": priority,
                "description": description,
                "estimate": est_map,
                "estimate_total": est_total,
                "change_type": change_type,
                "target_requirement_id": target_requirement_id,
                "target_code": target_code,
                "terminal": terminal,
                "role": role,
                "layer": layer,
                "page_name": page_name,
                "backend_dependencies": list(backend_dependencies or []),
                "acceptance": [
                    str(item).strip()
                    for item in (acceptance or [])
                    if isinstance(item, str) and item.strip()
                ][:4],
            },
            rule_refs=[],
            process_refs=[],
            missing_slots=[],
            reasons=[reason],
            alternatives=[],
            confidence=0.92 if atom is not None else 0.86,
            score=0.92 if atom is not None else 0.86,
            status="pending_review",
        )
        session.add(cand)
        created.append(cand)


def expand_matched_solutions(
    session: Session,
    actor: Actor,
    catalog: dict[str, list[dict[str, Any]]],
    matched_solution_codes: list[str],
    sink: CandidateSink,
) -> None:
    """阶段 1：展开命中的 L1 行业方案。"""
    if not matched_solution_codes:
        return
    sol_id_by_code = {s["code"]: s["id"] for s in catalog["solutions"]}
    for sol_code in matched_solution_codes[:2]:
        sol_id = sol_id_by_code.get(sol_code)
        if not sol_id:
            continue
        try:
            sol_detail = get_industry_solution(session, actor.tenant_id, sol_id)
        except Exception:
            continue
        for mod in sol_detail.get("modules") or []:
            mod_l1 = str(mod.get("variant_name") or sol_detail.get("name") or "核心模块")
            for grp in mod.get("groups") or []:
                mod_l2 = str(grp.get("feature_group") or "标准功能")
                for item in grp.get("items") or []:
                    if not item.get("enabled", True):
                        continue
                    atom_obj = session.get(Atom, item["atom_id"]) if item.get("atom_id") else None
                    ver_obj = (
                        session.get(AtomVersion, atom_obj.current_version_id)
                        if atom_obj and atom_obj.current_version_id
                        else None
                    )
                    sink.add(
                        name=str(item.get("atom_name") or ""),
                        module_l1=mod_l1,
                        module_l2=mod_l2,
                        origin="reuse",
                        priority="P0" if item.get("requirement_mode") == "required" else "P1",
                        description=str(item.get("statement") or ""),
                        estimate=_normalize_estimate(item.get("effective_estimate")),
                        atom=atom_obj,
                        version=ver_obj,
                        reason=f"命中行业方案 {sol_code}",
                    )


def expand_matched_modules(
    session: Session,
    actor: Actor,
    catalog: dict[str, list[dict[str, Any]]],
    matched_module_codes: list[str],
    sink: CandidateSink,
) -> None:
    """阶段 2：展开命中的 L2 功能模块变体。"""
    if not matched_module_codes:
        return
    mod_id_by_code = {m["code"]: m["id"] for m in catalog["modules"]}
    for mod_code in matched_module_codes[:4]:
        mod_id = mod_id_by_code.get(mod_code)
        if not mod_id:
            continue
        try:
            mod_detail = get_module_variant(session, actor.tenant_id, mod_id)
        except Exception:
            continue
        mod_l1 = str(mod_detail.get("name") or mod_code)
        for grp in mod_detail.get("groups") or []:
            mod_l2 = str(grp.get("feature_group") or "标准功能")
            for item in grp.get("items") or []:
                atom_obj = session.get(Atom, item["atom_id"]) if item.get("atom_id") else None
                ver_obj = (
                    session.get(AtomVersion, atom_obj.current_version_id)
                    if atom_obj and atom_obj.current_version_id
                    else None
                )
                sink.add(
                    name=str(item.get("atom_name") or ""),
                    module_l1=mod_l1,
                    module_l2=mod_l2,
                    origin="reuse",
                    priority="P0" if item.get("requirement_mode") == "required" else "P1",
                    description=str(item.get("statement") or ""),
                    estimate=_normalize_estimate(item.get("effective_estimate")),
                    atom=atom_obj,
                    version=ver_obj,
                    reason=f"命中功能模块 {mod_code}",
                )


def collect_intent_candidates(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    intents: list[dict[str, Any]],
    sink: CandidateSink,
) -> None:
    """阶段 4：兼容旧版结构化 intents 提议路径。"""
    for intent in intents:
        if not intent.get("action") or not intent.get("object"):
            continue
        try:
            proposed = propose_candidates_for_intent(session, actor, run, intent)
        except Exception:
            proposed = []
        if not proposed and intent.get("module"):
            fallback = {**intent, "module": None}
            try:
                proposed = propose_candidates_for_intent(session, actor, run, fallback)
            except Exception:
                proposed = []
        for candidate in proposed:
            key = (candidate.template_id, candidate.atom_version_id, candidate.object_type)
            if key in sink.seen:
                continue
            sink.seen.add(key)
            sink.created.append(candidate)
