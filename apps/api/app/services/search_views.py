"""Atom 搜索的打分、分面计数与列表读模型（enrich/hit）。

打分规则（保持与原 search_service._score 一致）：
- 整词命中按 code/name/别名/statement/全文 递减加分；
- 分词命中全文倒排 +8，正文命中 +3；单字 token 在多字查询里忽略；
- 多 token 查询至少命中两个有效词，除非整句原样出现。
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models import (
    AcceptanceCriterion,
    Atom,
    AtomFamily,
    AtomSearch,
    AtomVersion,
    ProjectRequirement,
    VariantOption,
)


def _phrase_score(
    q: str,
    row: AtomSearch,
    code: str,
    name: str,
    statement: str,
    search_text: str,
    matched: list[str],
) -> float:
    if q == code or q == name:
        matched.append(q)
        return 120
    if q and q in name:
        matched.append(q)
        return 70
    if q and q in code:
        matched.append(q)
        return 60
    if q and any(q in str(alias).lower() for alias in row.aliases):
        matched.append(q)
        return 55
    if q and q in statement:
        matched.append(q)
        return 30
    if q and q in search_text:
        matched.append(q)
        return 12
    return 0.0


def _token_score(
    tokens: list[str],
    q: str,
    token_set: set[str],
    search_text: str,
    matched: list[str],
) -> float:
    score = 0.0
    for token in tokens:
        # A single CJK character is too weak a signal for multi-character queries.
        if len(token) == 1 and len(q) > 1:
            continue
        if token in token_set:
            score += 8
            if token not in matched:
                matched.append(token)
        elif token and token in search_text:
            score += 3
            if token not in matched:
                matched.append(token)
    return score


def _enough_signal(q: str, search_text: str, matched: list[str], tokens: list[str]) -> bool:
    # For multi-token queries, one weak token match is not enough unless the
    # full query appears verbatim. This keeps "微信支付" from returning every
    # atom that merely mentions 微信 or 支付.
    meaningful = [token for token in tokens if len(token) > 1]
    if len(q) > 1 and q not in meaningful:
        meaningful.append(q)
    if len(meaningful) >= 2 and q not in search_text:
        matched_meaningful = [token for token in matched if token in meaningful]
        if len(matched_meaningful) < 2:
            return False
    return True


def score_row(row: AtomSearch, query: str, tokens: list[str]) -> tuple[float, list[str]]:
    q = query.strip().lower()
    score = 0.0
    matched: list[str] = []
    code = row.code.lower()
    name = row.name.lower()
    statement = (row.statement or "").lower()
    search_text = (row.search_text or "").lower()
    token_set = set((row.tokens or "").split())

    score += _phrase_score(q, row, code, name, statement, search_text, matched)
    score += _token_score(tokens, q, token_set, search_text, matched)
    if not matched:
        return 0.0, []
    if not _enough_signal(q, search_text, matched, tokens):
        return 0.0, []

    if row.status == "published":
        score += 5
    elif row.status == "deprecated":
        score -= 20
    return score, matched


def facet_counts(rows: list[AtomSearch]) -> dict[str, Counter[str]]:
    counts: dict[str, Counter[str]] = {
        "families": Counter(),
        "terminals": Counter(),
        "roles": Counter(),
        "domains": Counter(),
        "capabilities": Counter(),
        "subcapabilities": Counter(),
        "industries": Counter(),
        "requirement_types": Counter(),
    }
    for row in rows:
        if row.family_id:
            counts["families"][row.family_id] += 1
        for terminal in row.terminals or []:
            counts["terminals"][str(terminal)] += 1
        for role in row.roles or []:
            counts["roles"][str(role)] += 1
        for domain in row.domain_tags or []:
            counts["domains"][str(domain)] += 1
        if row.capability:
            counts["capabilities"][row.capability] += 1
        if row.subcapability:
            counts["subcapabilities"][row.subcapability] += 1
        if row.industry:
            counts["industries"][row.industry] += 1
        if row.requirement_type:
            counts["requirement_types"][row.requirement_type] += 1
    return counts


def enrich(session: Session, page: list[AtomSearch]) -> dict[str, dict[str, Any]]:
    """Batch-load the fields the table needs, avoiding one query per row."""
    if not page:
        return {}
    atom_ids = list({row.atom_id for row in page})
    version_ids = list({row.version_id for row in page})

    versions = {
        version.id: version
        for version in session.exec(
            select(AtomVersion).where(col(AtomVersion.id).in_(version_ids))
        ).all()
    }
    atoms = {
        atom.id: atom for atom in session.exec(select(Atom).where(col(Atom.id).in_(atom_ids))).all()
    }
    version_counts = dict(
        session.exec(
            select(AtomVersion.atom_id, func.count())
            .where(col(AtomVersion.atom_id).in_(atom_ids))
            .group_by(col(AtomVersion.atom_id))
        ).all()
    )
    variant_counts = dict(
        session.exec(
            select(VariantOption.atom_version_id, func.count())
            .where(col(VariantOption.atom_version_id).in_(version_ids))
            .group_by(col(VariantOption.atom_version_id))
        ).all()
    )
    acceptance_counts = dict(
        session.exec(
            select(AcceptanceCriterion.owner_id, func.count())
            .where(
                AcceptanceCriterion.owner_type == "atom_version",
                col(AcceptanceCriterion.owner_id).in_(version_ids),
            )
            .group_by(col(AcceptanceCriterion.owner_id))
        ).all()
    )
    usage_counts = dict(
        session.exec(
            select(col(AtomVersion.atom_id), func.count(col(ProjectRequirement.id)))
            .join(
                ProjectRequirement, col(ProjectRequirement.atom_version_id) == col(AtomVersion.id)
            )
            .where(col(AtomVersion.atom_id).in_(atom_ids))
            .group_by(col(AtomVersion.atom_id))
        ).all()
    )
    family_ids = {atom.family_id for atom in atoms.values() if atom.family_id}
    families = (
        {
            family.id: family
            for family in session.exec(
                select(AtomFamily).where(col(AtomFamily.id).in_(family_ids))
            ).all()
        }
        if family_ids
        else {}
    )

    result: dict[str, dict[str, Any]] = {}
    for row in page:
        version = versions.get(row.version_id)
        atom = atoms.get(row.atom_id)
        estimate_total = 0.0
        if version and isinstance(version.estimate, dict):
            estimate_total = round(
                sum(
                    float(value)
                    for value in version.estimate.values()
                    if isinstance(value, (int, float))
                ),
                2,
            )
        family = families.get(atom.family_id) if atom and atom.family_id else None
        result[row.atom_id] = {
            "semver": version.semver if version else None,
            "version_count": int(version_counts.get(row.atom_id, 0)),
            "estimate_total": estimate_total,
            "variant_count": int(variant_counts.get(row.version_id, 0)),
            "acceptance_count": int(acceptance_counts.get(row.version_id, 0)),
            "usage_count": int(usage_counts.get(row.atom_id, 0)),
            "family_id": atom.family_id if atom else None,
            "family_name": family.name if family else None,
            "quality_score": atom.quality_score if atom else 0.0,
            "updated_at": atom.updated_at.isoformat() if atom and atom.updated_at else None,
        }
    return result


def hit(
    row: AtomSearch,
    score: float,
    matched: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "atom_id": row.atom_id,
        "version_id": row.version_id,
        "code": row.code,
        "name": row.name,
        "aliases": row.aliases,
        "statement": row.statement,
        "module_path": row.module_path,
        "family_id": row.family_id,
        "family_name": (extra or {}).get("family_name"),
        "module_id": row.module_id,
        "capability_template_ids": row.capability_template_ids,
        "object_type": row.object_type,
        "capability": row.capability,
        "subcapability": row.subcapability,
        "industry": row.industry,
        "requirement_type": row.requirement_type,
        "quality_score": row.quality_score,
        "tags": row.tags,
        "terminals": row.terminals,
        "roles": row.roles,
        "status": row.status,
        "score": round(score, 2),
        "matched_terms": matched,
    }
    if extra:
        payload.update(extra)
    return payload
