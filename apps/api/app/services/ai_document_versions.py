"""文档生成任务与历史版本。一次生成用一个归档清单，两份正文同时生效。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select as sql_select
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict, forbidden, not_found
from app.models import DocumentManifest, DocumentTemplate, DocumentVersion
from app.models.base import utcnow
from app.services import (
    audit_service,
    confirmation,
    project_flow_service,
    project_service,
    scope_readiness,
)
from app.services.ai_document_prototype import (
    has_generation_in_progress,
    latest_ready_prototype,
)
from app.services.ai_requirement_document_memory import confirmed_project_memories
from app.services.ai_requirement_document_source import build_document_payload
from app.services.common import canonical_hash
from app.services.project_document.assembly import build_export_context
from app.services.project_document.constants import ExportAudience

type Data = dict[str, Any]
SCHEMA = "atomicreq.ai-document.v1"
AUDIENCES: tuple[ExportAudience, ...] = ("customer", "internal")
MAX_AGE = timedelta(minutes=15)


@dataclass
class Source:
    context: Data
    prototype: Data | None
    payloads: dict[str, Data]
    baseline_id: str | None = None
    in_progress: bool = False

    @property
    def fingerprint(self) -> str:
        return canonical_hash({a: p["sourceHash"] for a, p in self.payloads.items()})

    @property
    def readiness(self) -> Data | None:
        raw = self.context.get("readiness")
        return raw if isinstance(raw, dict) else None

    @property
    def final_blocker_kind(self) -> str | None:
        if self.context.get("confirmation_evidence") not in (None, "recorded"):
            return "confirmation_evidence"
        if confirmation.gate(self.context["questions"])["unresolved_count"] != 0:
            return "questions"
        if self.prototype and self.prototype.get("open_count"):
            return "prototype_annotations"
        if self.readiness is not None and not self.readiness.get("ready"):
            return "readiness"
        return None

    @property
    def final_blocker(self) -> str:
        kind = self.final_blocker_kind
        if kind == "confirmation_evidence":
            return "当前版本缺少可核实的确认记录，请先核对需求范围。"
        if kind == "questions":
            return "请先处理必答问题，再确认正式版。"
        if kind == "prototype_annotations":
            return "请先处理未完成的原型批注，将已确认的调整写入功能清单。"
        if kind == "readiness" and self.readiness is not None:
            blockers = self.readiness.get("blockers") or []
            if blockers:
                return str(blockers[0].get("message") or "")
        return ""


def current_source(session: Session, actor: Actor, project_id: str) -> Source:
    ctx = build_export_context(session, actor, project_id, "internal")
    prototype = latest_ready_prototype(session, actor, project_id)
    ctx["memories"] = confirmed_project_memories(session, actor, project_id)
    ctx["flows"] = project_flow_service.list_flows(session, actor, project_id)
    ctx["readiness"] = scope_readiness.evaluate_scope_readiness(session, actor, project_id)
    baseline_id = None
    if ctx["project"]["revision_locked"]:
        project = project_service.require_project_access(session, project_id, actor)
        review = project_service.latest_review(session, project)
        baseline_id = review.baseline_id if review else None
    return Source(
        ctx,
        prototype,
        {a: build_document_payload(ctx, prototype, a) for a in AUDIENCES},
        baseline_id,
        has_generation_in_progress(session, actor, project_id),
    )


def history(
    session: Session, actor: Actor, project_id: str, audience: ExportAudience
) -> list[Data]:
    """列表仅读取索引和状态，选择一个版本时才读取长正文。"""
    v, m = DocumentVersion, DocumentManifest
    info = col(v.rendered)
    statement = (
        sql_select(
            col(v.id),
            col(v.created_at),
            col(v.status),
            info["phase"].as_string(),
            info["source_hash"].as_string(),
            info["error"].as_string(),
            info["has_conflicts"].as_boolean(),
            info["with_prototype"].as_boolean(),
        )
        .join(m, col(v.manifest_id) == col(m.id))
        .where(
            col(m.project_id) == project_id,
            col(m.tenant_id) == actor.tenant_id,
            col(v.tenant_id) == actor.tenant_id,
            info["schema"].as_string() == SCHEMA,
            info["audience"].as_string() == audience,
        )
        .order_by(col(v.created_at).desc(), col(v.id).desc())
    )
    return [
        dict(
            id=vid,
            created_at=created.isoformat(),
            status=status,
            phase=phase,
            source_hash=fingerprint,
            error=error,
            has_conflicts=blocked,
            with_prototype=linked,
        )
        for vid, created, status, phase, fingerprint, error, blocked, linked in session.execute(
            statement
        )
    ]


def _status(row: Data, fingerprint: str) -> tuple[str, str]:
    if not row:
        return "empty", "原型首次发布后会自动撰写初稿，也可直接按功能清单生成。"
    if row["source_hash"] != fingerprint:
        return "stale", "需求、工时或原型已变化。请核对本期范围后重新生成。"
    if row["status"] == "generating":
        start = datetime.fromisoformat(row["created_at"]).replace(tzinfo=UTC)
        if utcnow() - start > MAX_AGE:
            return "failed", "上次生成已超时，请重试。"
        return "generating", "AI 正在撰写客户交付版与内部评审版，可离开本页。"
    if row["status"] not in ("draft", "final"):
        return "failed", row.get("error") or "文档生成失败，请重试。"
    return "ready", ""


def _display_version_id(
    selected: Data | None, row: Data, completed: list[Data], status: str
) -> str | None:
    if selected:
        return selected["id"]
    if status in ("ready", "stale"):
        return row.get("id")
    if status in ("generating", "failed") and completed:
        # 正在重新生成或最新一次失败时，仍保留最近一份已完成归档供只读对照。
        return completed[0]["id"]
    return None


def generation_state(
    source: Source, actor: Actor, rows: list[Data], version_id: str | None = None
) -> Data:
    completed = [row for row in rows if row["status"] in ("draft", "final")]
    selected = next((r for r in completed if r["id"] == version_id), None) if version_id else None
    if version_id and not selected:
        raise not_found("需求文档", version_id)
    row = selected or (rows[0] if rows else {})
    status, message = _status(row, source.fingerprint)
    can_write = actor.has_permission("scope.edit") and bool(source.context["included"])
    final = status == "ready" and row["phase"] == "final"
    editable = can_write and not version_id and not final and status != "generating"
    if not row and source.prototype:
        message = "已有可预览原型，生成初稿后即可对照功能清单核对。"
    if source.in_progress:
        editable = False
        message = "原型正在生成，发布后再核对文档。"
    elif not source.context["included"]:
        message = "请先在功能清单纳入本期需求。"
    elif status == "ready" and not final:
        message = source.final_blocker
    has_conflicts = any(
        r.get("has_conflicts") and r["source_hash"] == source.fingerprint for r in completed
    )
    blocker_kind: str | None = None
    if has_conflicts:
        blocker_kind = "conflicts"
        message = (
            "原型与需求存在分歧。请对照两版第 8 章的待确认事项，"
            "将结论写回功能清单或修正原型后再生成正式版。"
        )
    elif status == "ready" and not final and source.final_blocker_kind:
        blocker_kind = source.final_blocker_kind
    elif (
        not final
        and not source.in_progress
        and source.context["included"]
        and source.final_blocker_kind == "readiness"
    ):
        blocker_kind = "readiness"
        if status == "empty":
            message = source.final_blocker
    return {
        "status": status,
        "phase": row.get("phase"),
        "message": message,
        "blocker_kind": blocker_kind,
        "can_generate": bool(editable and status != "ready"),
        "can_finalize": bool(editable and not source.final_blocker and not has_conflicts),
        "has_prototype": bool(source.prototype),
        "has_conflicts": has_conflicts,
        "source_hash": source.fingerprint,
        "version_id": row.get("id"),
        "display_version_id": _display_version_id(selected, row, completed, status),
        "created_at": row.get("created_at"),
        "history": [{k: r[k] for k in ("id", "created_at", "phase")} for r in completed],
    }


def read_version(session: Session, actor: Actor, state: Data) -> Data | None:
    target_id = state.get("display_version_id") or state.get("version_id")
    if not target_id or state["status"] not in ("ready", "stale", "generating", "failed"):
        return None
    row = session.get(DocumentVersion, target_id)
    if not row or row.tenant_id != actor.tenant_id or row.status not in ("draft", "final"):
        return None
    if not row.markdown or canonical_hash(row.rendered) != row.content_hash:
        raise conflict("DOCUMENT_HASH_INVALID", "文档内容校验未通过，请重新生成。")
    document = row.rendered["document"]
    if document["copy_text"] != row.markdown:
        raise conflict("DOCUMENT_HASH_INVALID", "文档正文与归档版本不一致。")
    return document


def _template(session: Session, actor: Actor) -> DocumentTemplate:
    # 模板表有租户唯一约束，不在生成任务里提交无关的模板变更。
    from sqlalchemy.dialects.postgresql import insert

    from app.services.doc_templates import DEFAULT_TEMPLATES

    template = next(t for t in DEFAULT_TEMPLATES if t["key"] == "requirement_spec")
    stmt = (
        insert(DocumentTemplate)
        .values(**template, tenant_id=actor.tenant_id)
        .on_conflict_do_nothing(index_elements=["tenant_id", "key"])
    )
    session.execute(stmt)
    return session.exec(
        select(DocumentTemplate).where(
            col(DocumentTemplate.tenant_id) == actor.tenant_id,
            col(DocumentTemplate.key) == "requirement_spec",
        )
    ).one()


def reserve(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    phase: str,
    source_hash: str | None = None,
    confirmed: bool = False,
    automatic: bool = False,
) -> tuple[Data, Source | None]:
    """同一项目串行登记，完成登记即释放行锁，模型写作期间不持有数据库连接。"""
    project_service.require_project_access(session, project_id, actor)
    if not actor.has_permission("scope.edit"):
        raise forbidden("DOCUMENT_GENERATE_FORBIDDEN", "当前账号无权撰写项目方案。")
    project_service.lock_project(session, project_id, actor.tenant_id)
    rows = history(session, actor, project_id, "customer")
    source = current_source(session, actor, project_id)
    if automatic and any(row.get("with_prototype") or row["phase"] == "final" for row in rows):
        return {}, None
    state = generation_state(source, actor, rows)
    if source.in_progress:
        raise conflict("DOCUMENT_PROTOTYPE_RUNNING", "原型生成中，请等待页面发布。")
    if not source.context["included"]:
        raise conflict("DOCUMENT_EMPTY", "请先在功能清单中纳入本期需求。")
    if automatic and not source.prototype:
        return {}, None
    _verify_confirmation(source, state, source_hash, phase, confirmed)
    if state["status"] == "generating" or (
        state["status"] == "ready" and (phase == "draft" or state["phase"] == "final")
    ):
        return {"status": state["status"], "version_id": state["version_id"]}, None
    template = _template(session, actor)
    proto = source.prototype or {}
    manifest = DocumentManifest(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        template_id=template.id,
        baseline_id=source.baseline_id,
        status="generating",
        refs=[
            {
                "source_hash": source.fingerprint,
                "prototype_id": proto.get("id"),
                "prototype_hash": proto.get("fingerprint"),
                "phase": phase,
                "confirmed_by": actor.id if confirmed else None,
            }
        ],
    )
    session.add(manifest)
    session.flush()
    versions = {}
    for audience in AUDIENCES:
        payload = source.payloads[audience]
        data = {
            "schema": SCHEMA,
            "phase": phase,
            "audience": audience,
            "source_hash": source.fingerprint,
            "project": payload["project"],
            "with_prototype": bool(proto),
            "source": payload,
            "template": {"key": template.key, "name": template.name, "kind": template.kind},
        }
        label = "客户" if audience == "customer" else "内部"
        edition = "初稿" if phase == "draft" else "正式版"
        version = DocumentVersion(
            manifest_id=manifest.id,
            tenant_id=actor.tenant_id,
            content_version=f"{payload['project']['version']}-{edition}-{label}",
            status="generating",
            rendered=data,
            content_hash=canonical_hash(data),
        )
        session.add(version)
        versions[audience] = version.id
    audit_service.record(
        session,
        actor,
        object_type="document_manifest",
        object_id=manifest.id,
        action="generation_requested",
        after={
            "project_id": project_id,
            "phase": phase,
            "source_hash": source.fingerprint,
            "automatic": automatic,
        },
    )
    result = {
        "status": "generating",
        "version_id": versions["customer"],
        "manifest_id": manifest.id,
    }
    session.commit()
    return result, source


def _verify_confirmation(
    source: Source, state: Data, source_hash: str | None, phase: str, confirmed: bool
) -> None:
    if phase not in ("draft", "final"):
        raise conflict("DOCUMENT_PHASE_INVALID", "文档阶段只能是初稿或正式版。")
    if phase == "final" and state["has_conflicts"]:
        raise conflict("DOCUMENT_PROTOTYPE_CONFLICT", state["message"])
    if (source_hash and source_hash != source.fingerprint) or (
        phase == "final" and not source_hash
    ):
        raise conflict("DOCUMENT_SOURCE_CHANGED", "确认期间资料已变化，请刷新并重新核对。")
    if phase == "final" and (not confirmed or source.final_blocker):
        raise conflict(
            "DOCUMENT_CONFIRMATION_REQUIRED",
            source.final_blocker or "请先确认本期范围与原型走查结论。",
        )
