"""Pi-backed system-level requirement assembly.

The model understands the conversation against the company's L1 Industry Solutions,
L2 Module Variants, and L3 Standard Features catalog, and proposes a complete
hierarchical system plan (L1 module -> L2 module -> L3 feature).
Candidates are resolved and persisted by the controlled server-side pipeline;
requirements still require the normal human review transaction (ADR-0003).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import (
    AgentAssemblyRun,
    AtomVersion,
    BusinessRuleVersion,
    ProjectRequirement,
    ProjectRuleConfig,
)
from app.schemas.capability import AssemblyChatRequest
from app.services import (
    ai_config_service,
    ai_requirement_auto_apply,
    guard_rules,
    project_flow_service,
    project_memory_catalog,
    project_memory_pipeline,
    project_service,
)
from app.services.agent_assembly_proposal import replay_for_key
from app.services.agent_assembly_runs import get_run
from app.services.ai_requirement_chat_candidates import (
    CandidateSink,
    collect_intent_candidates,
    expand_matched_modules,
    expand_matched_solutions,
)
from app.services.ai_requirement_chat_context import (
    _existing_flows,
    _module_scope_summary,
)
from app.services.ai_requirement_chat_features import materialize_system_features
from app.services.ai_requirement_chat_run import (
    invoke_agent,
    iter_stream_events,
    requirement_prompt_version,
    tool_execution_context,
)
from app.services.ai_requirement_guard import clarify_rounds, submission_problems
from app.services.ai_requirement_project_scope import (
    _pending_candidates,
    _project_requirements,
    _scope_keys,
)
from app.services.ai_requirement_reply import new_run, parse_model_reply
from app.services.asset_hierarchy_service_solutions import list_industry_solutions
from app.services.asset_hierarchy_service_variants import list_module_variants
from app.services.rule_service_common import PUBLISHED_RULE_VERSION


def _model_error(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail={"code": "MODEL_UNAVAILABLE", "message": message},
    )


def _referenced_rule_refs(value: Any) -> tuple[set[str], set[str]]:
    """收集任意结构里的 rule_id / rule_version_id 引用（含尚未确认的条目）。"""
    rule_ids: set[str] = set()
    version_ids: set[str] = set()
    stack: list[Any] = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, target in (("rule_id", rule_ids), ("rule_version_id", version_ids)):
                ref = node.get(key)
                if isinstance(ref, str) and ref.strip():
                    target.add(ref)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return rule_ids, version_ids


def _withdrawn_rule_terms(session: Session, actor: Actor, project_id: str) -> set[str]:
    """本项目引用过的规则里，版本已不是 published 的原文。

    撤回后的规则不再随 project_rules / requirements 下发，其原文同样不能随对话
    历史回灌模型，否则模型会把已撤回口径当成仍然有效的约束。

    按 rule_id 而非只按版本号收集：项目规则配置是 upsert，改指向新版本后旧版本的
    引用会消失，而旧版本仍可能被撤回，此时它的原文同样不能回灌。
    """
    rule_ids: set[str] = set()
    version_ids: set[str] = set()
    for row in session.exec(
        select(ProjectRuleConfig).where(
            ProjectRuleConfig.tenant_id == actor.tenant_id,
            ProjectRuleConfig.project_id == project_id,
        )
    ).all():
        if row.rule_id:
            rule_ids.add(str(row.rule_id))
        if row.rule_version_id:
            version_ids.add(str(row.rule_version_id))
    for project_rules, atom_rules in session.exec(
        select(ProjectRequirement.project_rules, AtomVersion.rules)
        .outerjoin(
            AtomVersion,
            (col(AtomVersion.id) == ProjectRequirement.atom_version_id)
            & (col(AtomVersion.tenant_id) == actor.tenant_id),
        )
        .where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
        )
    ).all():
        for values in (project_rules, atom_rules):
            refs_rule_ids, refs_version_ids = _referenced_rule_refs(values)
            rule_ids |= refs_rule_ids
            version_ids |= refs_version_ids
    conditions = []
    if version_ids:
        conditions.append(col(BusinessRuleVersion.id).in_(version_ids))
    if rule_ids:
        conditions.append(col(BusinessRuleVersion.rule_id).in_(rule_ids))
    if not conditions:
        return set()
    versions = session.exec(
        select(BusinessRuleVersion).where(
            BusinessRuleVersion.tenant_id == actor.tenant_id,
            BusinessRuleVersion.status != PUBLISHED_RULE_VERSION,
            or_(*conditions),
        )
    ).all()
    return {str(row.statement).strip().casefold() for row in versions if row.statement}


def _history(
    session: Session, actor: Actor, project_id: str, limit: int = 8
) -> list[dict[str, str]]:
    withdrawn_terms = _withdrawn_rule_terms(session, actor, project_id)
    excluded = session.exec(
        select(
            ProjectRequirement.code, ProjectRequirement.name, ProjectRequirement.assembly_run_id
        ).where(
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.status == "excluded",
        )
    ).all()
    excluded_runs = {run_id for _, _, run_id in excluded if run_id}
    excluded_terms = {
        term.casefold() for code, name, _ in excluded for term in (code, name) if term
    }
    rows = list(
        session.exec(
            select(AgentAssemblyRun)
            .where(
                AgentAssemblyRun.tenant_id == actor.tenant_id,
                AgentAssemblyRun.project_id == project_id,
            )
            .order_by(col(AgentAssemblyRun.created_at).desc(), col(AgentAssemblyRun.id).desc())
            .limit(limit)
        ).all()
    )
    result: list[dict[str, str]] = []
    for run in reversed(rows):
        turn = "\n".join(filter(None, (run.input_text, run.assistant_text, run.error))).casefold()
        if (
            run.id in excluded_runs
            or any(term in turn for term in excluded_terms)
            or any(term in turn for term in withdrawn_terms)
        ):
            continue
        result.append({"role": "user", "text": run.input_text})
        if run.assistant_text:
            result.append({"role": "assistant", "text": run.assistant_text})
        elif run.error:
            result.append({"role": "assistant", "text": f"上一轮失败：{run.error}"})
    return result


def _solution_catalog(session: Session, actor: Actor) -> list[dict[str, Any]]:
    """L1 行业方案精简索引（仅 active 行，含 id 供落库展开）。"""
    try:
        raw_solutions = list_industry_solutions(session, actor.tenant_id, status_filter="active")
    except Exception:
        raw_solutions = []
    return [
        {
            "id": s["id"],
            "code": s["code"],
            "name": s["name"],
            "industry_name": s.get("industry_name"),
        }
        for s in raw_solutions
    ]


def _asset_catalog(session: Session, actor: Actor) -> dict[str, list[dict[str, Any]]]:
    """L1/L2 精简目录：L1 供 init payload 与命中展开，L2 只供落库展开。"""
    module_rows: list[dict[str, Any]] = []
    try:
        module_rows = [
            {"id": m["id"], "code": m["code"], "name": m["name"]}
            for m in list_module_variants(session, actor.tenant_id, status_filter="active")
        ]
    except Exception:
        module_rows = []
    return {"solutions": _solution_catalog(session, actor), "modules": module_rows}


def _invoke_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """同步路径调用模型；只读工具走调用方设置的 tool_execution_context。"""
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        raise _model_error("共享 AI 配置不完整，请先在 Agent 配置中完成模型设置")
    try:
        return invoke_agent(payload)
    except RuntimeError as exc:
        raise _model_error(str(exc)) from exc


def build_chat_agent_payload(
    session: Session, actor: Actor, project: Any, payload: AssemblyChatRequest
) -> dict[str, Any]:
    """组装需求装配 Pi 会话的输入；普通请求与流式请求共用。

    初始 payload 只给检索入口，不再全量下发 L2/L3：L1 行业方案精简索引、
    项目模块级需求计数摘要、最近对话与已有流程。全量明细由模型按需通过
    search_standard_assets / inspect_project_scope 等只读工具拉取。
    """
    requirements = _project_requirements(session, actor, project.id)
    pending_candidates = _pending_candidates(session, actor, project.id)
    return {
        "project": {
            "id": project.id,
            "code": project.code,
            "name": project.name,
            "industry": project.industry,
            "endpoints": list(project.endpoints or []),
            "tech_stack": list(project.tech_stack or []),
        },
        # L0 常驻红线 + L1 全量记忆目录（紧凑索引）；L2 全文靠 read_project_memories 按需拉取。
        "memory_catalog": project_memory_catalog.build_memory_catalog(
            session, actor.tenant_id, project.id
        ),
        "catalog": {"solutions": _solution_catalog(session, actor)},
        "module_scope": _module_scope_summary(requirements),
        "scope_counts": {
            "included": len(requirements),
            "pending": len(pending_candidates),
        },
        "message": payload.message,
        "history": _history(session, actor, project.id),
        "flows": _existing_flows(session, actor, project.id),
        "assembly_mode": ("increment" if (requirements or pending_candidates) else "bootstrap"),
        "clarify_rounds": clarify_rounds(session, actor, project.id),
        "model": payload.model or "",
    }


def prepare_chat_stream(
    session: Session, actor: Actor, payload: AssemblyChatRequest
) -> dict[str, Any]:
    """流式聊天前置校验：项目可访问、可编辑，并组装 Pi 会话输入。"""
    project = project_service.require_project_access(session, payload.project_id, actor)
    project_service.ensure_editable(session, project.id, actor.tenant_id)
    return build_chat_agent_payload(session, actor, project, payload)


def iter_chat_stream_events(
    agent_payload: dict[str, Any], session: Session | None = None, actor: Actor | None = None
) -> Iterator[dict[str, Any]]:
    """启动 Pi 双向会话，把 NDJSON 事件流翻译成 delta / result / error。

    session/actor 用于模型发起只读工具请求时在当前请求上下文中执行查询。
    """
    yield from iter_stream_events(agent_payload, session, actor)


def _run_status(parsed: Any, sink: CandidateSink, flows_touched: int) -> tuple[str, str | None]:
    if parsed.phase == "clarify" and not sink.created and not flows_touched and parsed.questions:
        # 复用合法状态 pending_review，保持零迁移且不触发空意图报错。
        return "pending_review", None
    if not sink.created and not flows_touched:
        return "review_required", "模型未给出可装配的标准意图"
    if any(candidate.status == "review_required" for candidate in sink.created):
        return "review_required", None
    return "pending_review", None


def create_chat_run(
    session: Session,
    actor: Actor,
    payload: AssemblyChatRequest,
    preset_result: dict[str, Any] | None = None,
    preset_run_id: str | None = None,
) -> dict[str, Any]:
    project = project_service.require_project_access(session, payload.project_id, actor)
    if payload.idempotency_key:
        existing = replay_for_key(session, actor.tenant_id, payload.idempotency_key)
        if existing is not None:
            if (
                existing.actor_id != actor.user_id
                or existing.project_id != payload.project_id
                or existing.input_text != payload.message
            ):
                raise conflict(
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency key was already used for a different request",
                )
            return get_run(session, actor, existing.id)

    project_service.ensure_editable(session, project.id, actor.tenant_id)
    catalog = _asset_catalog(session, actor)
    # 流式接口已经把 Pi 会话跑完并拿到结果，这里直接落库，不重复调模型
    if preset_result is not None:
        result = preset_result
    else:
        with tool_execution_context(session, actor):
            result = _invoke_agent(build_chat_agent_payload(session, actor, project, payload))
    parsed = parse_model_reply(result, payload.model or "")
    data = {**(result.get("data") or {}), "phase": parsed.phase}
    problems = submission_problems(session, actor, project, data, parsed.system_features)
    if problems:
        raise _model_error("本轮提交没通过硬规则：" + guard_rules.problems_to_message(problems))
    existing_codes, existing_names = _scope_keys(session, actor, project.id)
    run = new_run(actor, project, payload, parsed, requirement_prompt_version())
    # 流式端点在流开始时就预发了 run 事件；落库时沿用同一 id，让前端
    # 流式期间的去重提示与最终 run.id 一致。非流式调用方不传 preset_run_id，
    # 仍由模型 default_factory 生成（行为不变）。
    # 幂等命中已有 run 时走上面的提前返回，不会走到这里：那条已有 run 的
    # id 与预生成的提示 id 不同，前端必须以 done 事件里的 run.id 为准。
    if preset_run_id:
        run.id = preset_run_id
    session.add(run)
    session.flush()

    sink = CandidateSink(session, actor, run, existing_codes, existing_names)
    # 1. 命中的 L1 行业方案与 2. L2 功能模块变体先落（reuse 优先），
    # 3. AI 提议的 system_features 与 4. 兼容旧版 intents 随后。
    expand_matched_solutions(session, actor, catalog, parsed.matched_solution_codes, sink)
    expand_matched_modules(session, actor, catalog, parsed.matched_module_codes, sink)
    materialize_system_features(session, actor, project.id, parsed.system_features, sink)
    collect_intent_candidates(session, actor, run, parsed.intents, sink)

    # AI 记忆提议：一律 pending，人工确认后才进生效目录（ADR-0003 门禁）。
    memory_proposals_created = len(
        project_memory_pipeline.create_ai_proposals(
            session, actor, project.id, run_id=run.id, proposals=parsed.memory_proposals
        )
    )

    flows_result = project_flow_service.upsert_agent_flows(
        session, actor, project.id, run.id, parsed.proposed_flows, commit=False
    )
    flows_touched = len(flows_result["created"]) + len(flows_result["updated"])

    run.status, run.error = _run_status(parsed, sink, flows_touched)
    session.add(run)
    session.commit()
    auto_applied = 0
    if parsed.phase == "assemble" and sink.created:
        auto_applied = ai_requirement_auto_apply.auto_apply_clean_candidates(
            session, actor, project.id, run, sink.created
        )
    detail = get_run(session, actor, run.id)
    return {
        **detail,
        "auto_applied_count": auto_applied,
        "memory_proposals_created": memory_proposals_created,
        "flows": flows_result,
    }
