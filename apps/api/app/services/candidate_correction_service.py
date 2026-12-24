from collections import defaultdict
from datetime import UTC
from typing import Literal, cast

from sqlalchemy import func, literal, or_, union_all
from sqlmodel import Session, SQLModel, col, select

from app.core.actor import Actor
from app.core.errors import conflict, forbidden, not_found
from app.models import (
    AcceptanceCriterion,
    AppUser,
    Atom,
    AtomSearch,
    AtomVersion,
    AuditEvent,
    BusinessRuleBinding,
    BusinessRuleVersion,
    CandidateRequirement,
    TestCaseTrace,
    VariantOption,
)
from app.schemas.atom import AtomCreate
from app.schemas.candidate import (
    CandidateReviewItem,
    CorrectionAction,
    CorrectionRequest,
    CreateDraft,
    DecisionAsset,
    DecisionDetail,
    DecisionRecord,
)
from app.services import audit_service, candidate_service, project_service
from app.services.atom_write_service import add_atom_draft, stage_draft_lifecycle


def _decided(actor: Actor):
    if not actor.can_publish:
        raise forbidden("CANDIDATE_REVIEW_FORBIDDEN", "需要资产入库审核权限")
    return select(CandidateRequirement).where(
        CandidateRequirement.tenant_id == actor.tenant_id,
        col(CandidateRequirement.review_status).in_(["accepted", "rejected"]),
        or_(
            col(CandidateRequirement.project_id).is_(None),
            col(CandidateRequirement.project_id).in_(
                project_service.visible_project_ids_statement(actor)
            ),
        ),
    )


def list_decisions(session: Session, actor: Actor, limit: int, offset: int) -> dict:
    query = _decided(actor)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.exec(
        query.order_by(col(CandidateRequirement.created_at).desc(), CandidateRequirement.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return {"total": total, "items": [candidate_service.candidate_dict(row) for row in rows]}


def _candidate(session: Session, actor: Actor, candidate_id: str, *, write: bool):
    query = _decided(actor).where(CandidateRequirement.id == candidate_id)
    row = session.exec(
        query.with_for_update(read=not write).execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        raise not_found("candidate_requirement", candidate_id)
    return row


def _history(session: Session, candidate: CandidateRequirement):
    events = session.exec(
        select(AuditEvent, AppUser.display_name)
        .outerjoin(
            AppUser,
            (col(AppUser.id) == AuditEvent.actor_id) & (AppUser.tenant_id == candidate.tenant_id),
        )
        .where(
            AuditEvent.tenant_id == candidate.tenant_id,
            AuditEvent.object_type == "candidate_requirement",
            AuditEvent.object_id == candidate.id,
            col(AuditEvent.action).in_(["accepted", "rejected", "corrected"]),
        )
        .order_by(col(AuditEvent.at), AuditEvent.id)
    ).all()
    records = []
    for event, display_name in events:
        before, after = event.before or {}, event.after or {}
        first = event.action != "corrected"
        records.append(
            DecisionRecord(
                id=event.id,
                # 查询已按 accepted/rejected/corrected 过滤，取值必然在字面量集合内
                action=cast(Literal["accepted", "rejected", "corrected"], event.action),
                from_status=before.get("status"),
                to_status=event.action if first else after.get("status"),
                previous_decision_id=before.get("previous_decision_id"),
                original_decision_id=event.id if first else before.get("original_decision_id"),
                actor_id=event.actor_id,
                actor_name=after.get("actor_name") or display_name,
                role=event.role,
                at=event.at.replace(tzinfo=UTC),
                reason=event.reason,
                atom_id=after.get("atom_id"),
                asset_effect=after.get("asset_effect"),
                asset_version_id=after.get("asset_version_id"),
            )
        )
    roots = [record for record in records if record.action != "corrected"]
    if len(roots) != 1:
        return records, "缺少首次裁决审计" if not roots else "历史中有多条首次裁决，需核对原始记录"
    children = defaultdict(list)
    for record in records:
        if record.action == "corrected":
            children[record.previous_decision_id].append(record)
    chain = roots.copy()
    while len(chain) < len(records):
        siblings = children.pop(chain[-1].id, [])
        if len(siblings) != 1:
            return records, "更正审计链存在分支或断点"
        child = siblings[0]
        if (
            child.original_decision_id != roots[0].id
            or child.from_status != chain[-1].to_status
            or child.to_status not in {"accepted", "rejected"}
            or child.from_status == child.to_status
            or (chain[-1].atom_id and child.atom_id != chain[-1].atom_id)
            or not child.atom_id
        ):
            return records, "更正记录与上一版本或关联资产不一致"
        chain.append(child)
    if chain[-1].to_status != candidate.review_status:
        return records, "当前裁决与审计历史不一致"
    return chain, None


def _reference_sources(
    session: Session, candidate: CandidateRequirement, atom: Atom, version_ids: list[str]
):
    predicates = defaultdict(list)
    tables = SQLModel.metadata.tables
    for table in tables.values():
        if table in (tables[AtomSearch.__tablename__], tables[VariantOption.__tablename__]):
            continue
        for key in table.foreign_keys:
            if key.target_fullname == "atom.id" and table is not tables[AtomVersion.__tablename__]:
                predicates[table].append(key.parent == atom.id)
            elif key.target_fullname == "atom_version.id":
                predicates[table].append(key.parent.in_(version_ids))
    predicates[tables[BusinessRuleBinding.__tablename__]].append(
        (BusinessRuleBinding.target_type == "atom") & (BusinessRuleBinding.target_id == atom.id)
    )
    version_hits = col(BusinessRuleVersion.applies_to_id).in_(version_ids)
    predicates[tables[BusinessRuleVersion.__tablename__]].append(
        (col(BusinessRuleVersion.applies_to_type) == "atom")
        & (col(BusinessRuleVersion.applies_to_id) == atom.id)
        | (col(BusinessRuleVersion.applies_to_type) == "atom_version") & version_hits
    )
    criteria = select(AcceptanceCriterion.id).where(
        col(AcceptanceCriterion.owner_type) == "atom_version",
        col(AcceptanceCriterion.owner_id).in_(version_ids),
    )
    predicates[tables[TestCaseTrace.__tablename__]].append(
        col(TestCaseTrace.criterion_id).in_(criteria)
    )
    sources = []
    for table, conditions in predicates.items():
        linked = select(1).select_from(table).where(or_(*conditions))
        if table is tables[CandidateRequirement.__tablename__]:
            linked = linked.where(CandidateRequirement.id != candidate.id)
        sources.append(select(literal(table.name)).where(linked.exists()))
    return sorted(session.scalars(union_all(*sources)).all())


def _asset_state(
    session: Session, candidate, history: list[DecisionRecord], blockers: list[str], write: bool
):
    recorded_id = history[-1].atom_id if history else None
    asset_id = _resolve_asset_id(candidate, history, blockers, recorded_id)
    accepted = candidate.review_status == "accepted"
    if _asset_link_mismatch(candidate, accepted, recorded_id):
        blockers.append("当前资产关联与裁决来源不符")
    if not asset_id:
        return None, None, CorrectionAction(target_status="accepted", asset_effect="create_draft")
    query = select(Atom).where(Atom.id == asset_id, Atom.tenant_id == candidate.tenant_id)
    if write:
        query = query.with_for_update()
    atom = session.exec(query.execution_options(populate_existing=True)).one_or_none()
    if atom is None:
        blockers.append("关联资产不存在或不可访问")
        return None, None, None
    query = select(AtomVersion).where(AtomVersion.atom_id == atom.id).order_by(AtomVersion.id)
    versions = session.exec(query.with_for_update() if write else query).all()
    published = (
        select(AuditEvent.id)
        .where(
            AuditEvent.tenant_id == candidate.tenant_id,
            AuditEvent.object_type == "atom_version",
            AuditEvent.action == "published",
            col(AuditEvent.after)["atom_id"].as_string() == atom.id,
        )
        .limit(1)
    )
    if _has_publish_history(versions, session, published):
        blockers.append("关联资产已有发布历史")
    if _version_flow_mismatch(versions, atom.current_version_id):
        blockers.append("关联资产已进入其他版本流程")
    expected_status = "draft" if accepted else "archived"
    if atom.status != expected_status:
        blockers.append(f"关联资产当前状态为 {atom.status}，预期 {expected_status}")
    _check_archive_history(history, accepted, atom.current_version_id, blockers)
    references = _reference_sources(session, candidate, atom, [version.id for version in versions])
    if references:
        blockers.append("关联资产存在下游引用（" + "、".join(references) + "）")
    asset = DecisionAsset(
        id=atom.id,
        name=atom.name,
        code=atom.code,
        status=atom.status,
        version_id=atom.current_version_id,
    )
    action = (
        CorrectionAction(target_status="rejected", asset_effect="archive_draft")
        if accepted
        else CorrectionAction(target_status="accepted", asset_effect="restore_draft")
    )
    return atom, asset, action


def _resolve_asset_id(candidate, history, blockers, recorded_id):
    asset_id = candidate.matched_atom_id or recorded_id
    if not asset_id and blockers:
        ids = {record.atom_id for record in history if record.atom_id}
        if len(ids) == 1:
            return ids.pop()
    return asset_id


def _asset_link_mismatch(candidate, accepted, recorded_id):
    return (accepted and (not recorded_id or recorded_id != candidate.matched_atom_id)) or (
        not accepted and candidate.matched_atom_id
    )


def _has_publish_history(versions, session, published):
    return any(
        version.published_at or version.status in {"published", "deprecated"}
        for version in versions
    ) or session.scalar(published)


def _version_flow_mismatch(versions, current_version_id):
    return (
        len(versions) != 1 or versions[0].status != "draft" or versions[0].id != current_version_id
    )


def _check_archive_history(history, accepted, current_version_id, blockers):
    if accepted:
        return
    last = history[-1] if history else None
    if not last or last.asset_effect != "archive_draft":
        blockers.append("缺少本候选更正归档的记录")
    elif last.asset_version_id and last.asset_version_id != current_version_id:
        blockers.append("当前版本与更正归档时的版本不一致")


def _detail(session: Session, candidate: CandidateRequirement, *, write: bool = False):
    history, problem = _history(session, candidate)
    blockers = [problem] if problem else []
    atom, asset, action = _asset_state(session, candidate, history, blockers, write)
    return DecisionDetail(
        candidate=CandidateReviewItem.model_validate(candidate_service.candidate_dict(candidate)),
        recorded_note=candidate.review_note,
        version=history[-1].id if history and not problem else None,
        history=history,
        asset=asset,
        available_actions=[action] if action and not blockers else [],
        blockers=blockers,
    ), atom


def get_decision(session: Session, actor: Actor, candidate_id: str) -> DecisionDetail:
    row = _candidate(session, actor, candidate_id, write=False)
    return _detail(session, row)[0]


def correct_decision(session: Session, actor: Actor, candidate_id: str, request: CorrectionRequest):
    candidate = _candidate(session, actor, candidate_id, write=True)
    detail, atom = _detail(session, candidate, write=True)
    recovery = {"next_action": "refresh_decision", "candidate_id": candidate.id}
    if detail.version and request.expected_version != detail.version:
        raise conflict(
            "CANDIDATE_DECISION_STALE", "该裁决已更新，请重读后重新确认", details=recovery
        )
    if not any(
        action.target_status == request.target_status
        and action.asset_effect == request.asset_effect
        for action in detail.available_actions
    ):
        raise conflict(
            "CANDIDATE_CORRECTION_BLOCKED",
            "；".join(detail.blockers) or "当前裁决不支持此操作",
            details=recovery,
        )
    if isinstance(request, CreateDraft):
        fields = request.draft.model_dump()
        fields["statement"] = fields["statement"] or candidate.statement or candidate.raw_text
        atom = add_atom_draft(session, actor, AtomCreate(**fields))
    else:
        # 可用操作校验已确认非 CreateDraft 分支存在关联资产
        assert atom is not None
        stage_draft_lifecycle(
            session,
            actor,
            atom,
            status="archived" if request.asset_effect == "archive_draft" else "draft",
        )
    before = {
        "status": candidate.review_status,
        "atom_id": candidate.matched_atom_id,
        "original_decision_id": detail.history[0].id,
        "previous_decision_id": detail.version,
    }
    candidate.review_status = request.target_status
    candidate.matched_atom_id = atom.id if request.target_status == "accepted" else None
    candidate.review_note = request.reason
    session.add(candidate)
    audit_service.record(
        session,
        actor,
        object_type="candidate_requirement",
        object_id=candidate.id,
        action="corrected",
        before=before,
        reason=request.reason,
        after={
            "status": request.target_status,
            "atom_id": atom.id,
            "asset_effect": request.asset_effect,
            "asset_version_id": atom.current_version_id,
            "actor_name": actor.name,
        },
    )
    session.flush()
    result = _detail(session, candidate)[0]
    session.commit()
    return result
