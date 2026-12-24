from typing import Any

from sqlmodel import Session, col, select

from app.models import AtomFamily, AtomSearch
from app.services.search_views import enrich as _enrich
from app.services.search_views import facet_counts as _facet_counts
from app.services.search_views import hit as _hit
from app.services.search_views import score_row as _score
from app.services.tokenizer import query_tokens


def _status_filter(statement: Any, *, status: str | None, include_drafts: bool) -> Any:
    if status:
        return statement.where(AtomSearch.status == status)
    if not include_drafts:
        return statement.where(col(AtomSearch.status).in_(["published", "deprecated"]))
    return statement


def _filter_statement(
    statement: Any,
    *,
    status: str | None,
    include_drafts: bool,
    module_path: str | None,
    capability: str | None,
    subcapability: str | None,
    industry: str | None,
    requirement_type: str | None,
    family_id: str | None,
    module_id: str | None,
    min_quality: float | None,
) -> Any:
    statement = _status_filter(statement, status=status, include_drafts=include_drafts)
    if module_path:
        statement = statement.where(AtomSearch.module_path.startswith(module_path))
    if capability:
        statement = statement.where(AtomSearch.capability == capability)
    if subcapability:
        statement = statement.where(AtomSearch.subcapability == subcapability)
    if industry:
        statement = statement.where(AtomSearch.industry == industry)
    if requirement_type:
        statement = statement.where(AtomSearch.requirement_type == requirement_type)
    if family_id:
        statement = statement.where(AtomSearch.family_id == family_id)
    if module_id:
        statement = statement.where(AtomSearch.module_id == module_id)
    if min_quality is not None:
        statement = statement.where(AtomSearch.quality_score >= min_quality)
    return statement


def _matching_rows(session: Session, statement: Any, q: str) -> list[AtomSearch]:
    if q and " " not in q and session.get_bind().dialect.name == "postgresql":
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        filtered = statement.where(
            (col(AtomSearch.search_text).ilike(pattern))
            | (col(AtomSearch.name).ilike(pattern))
            | (col(AtomSearch.code).ilike(pattern))
        )
        rows = list(session.exec(filtered.limit(5000)).all())
        if not rows:
            # Fall back to token scoring when the contiguous query has no match.
            rows = list(session.exec(statement.limit(5000)).all())
        return rows
    return list(session.exec(statement.limit(5000)).all())


def _filter_rows(
    rows: list[AtomSearch],
    *,
    domain: str | None,
    capability_template_id: str | None,
    object_type: str | None,
    terminal: str | None,
    role: str | None,
) -> list[AtomSearch]:
    if domain:
        rows = [row for row in rows if domain in (row.domain_tags or [])]
    if capability_template_id:
        rows = [
            row for row in rows if capability_template_id in (row.capability_template_ids or [])
        ]
    if object_type:
        rows = [row for row in rows if row.object_type == object_type]
    if terminal:
        rows = [row for row in rows if terminal in (row.terminals or [])]
    if role:
        rows = [row for row in rows if role in (row.roles or [])]
    return rows


def _scored_page(
    session: Session,
    rows: list[AtomSearch],
    q: str,
    tokens: list[str],
    *,
    offset: int,
    limit: int,
) -> tuple[int, list[dict[str, Any]], str]:
    scored: list[tuple[float, AtomSearch, list[str]]] = []
    for row in rows:
        score, matched = _score(row, q, tokens)
        if score > 0:
            scored.append((score, row, matched))
    scored.sort(key=lambda item: (-item[0], item[1].name))
    total = len(scored)
    page = scored[offset : offset + limit]
    extras = _enrich(session, [row for _, row, _ in page])
    items = [_hit(row, score, matched, extras.get(row.atom_id)) for score, row, matched in page]
    return total, items, "keyword"


def _browse_page(
    session: Session,
    rows: list[AtomSearch],
    *,
    offset: int,
    limit: int,
) -> tuple[int, list[dict[str, Any]], str]:
    total = len(rows)
    page = rows[offset : offset + limit]
    extras = _enrich(session, page)
    return total, [_hit(row, 0.0, [], extras.get(row.atom_id)) for row in page], "browse"


def search(
    session: Session,
    *,
    tenant_id: str,
    q: str = "",
    status: str | None = None,
    module_path: str | None = None,
    domain: str | None = None,
    capability: str | None = None,
    subcapability: str | None = None,
    industry: str | None = None,
    requirement_type: str | None = None,
    family_id: str | None = None,
    module_id: str | None = None,
    capability_template_id: str | None = None,
    object_type: str | None = None,
    terminal: str | None = None,
    role: str | None = None,
    min_quality: float | None = None,
    limit: int = 20,
    offset: int = 0,
    include_drafts: bool = False,
) -> tuple[int, list[dict[str, Any]], str]:
    statement = _filter_statement(
        select(AtomSearch).where(AtomSearch.tenant_id == tenant_id),
        status=status,
        include_drafts=include_drafts,
        module_path=module_path,
        capability=capability,
        subcapability=subcapability,
        industry=industry,
        requirement_type=requirement_type,
        family_id=family_id,
        module_id=module_id,
        min_quality=min_quality,
    )
    rows = _matching_rows(session, statement, q)
    rows = _filter_rows(
        rows,
        domain=domain,
        capability_template_id=capability_template_id,
        object_type=object_type,
        terminal=terminal,
        role=role,
    )
    tokens = query_tokens(q) if q else []

    if q:
        return _scored_page(session, rows, q, tokens, offset=offset, limit=limit)

    rows.sort(
        key=lambda row: (
            row.status != "published",
            not row.module_path.startswith("通用"),
            row.module_path,
            row.name,
        )
    )
    return _browse_page(session, rows, offset=offset, limit=limit)


def similar_atoms(
    session: Session,
    tenant_id: str,
    *,
    atom_id: str | None = None,
    text: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    rows = list(
        session.exec(
            select(AtomSearch).where(
                AtomSearch.tenant_id == tenant_id,
                col(AtomSearch.status).in_(["published", "deprecated"]),
            )
        ).all()
    )
    exclude_id = atom_id
    if atom_id:
        target = next((row for row in rows if row.atom_id == atom_id), None)
        if target is None:
            return []
        query = f"{target.name} {target.statement}"
    else:
        query = text or ""
    target_tokens = set(query_tokens(query))
    if not target_tokens:
        return []
    scored: list[tuple[float, AtomSearch, list[str]]] = []
    for row in rows:
        if row.atom_id == exclude_id:
            continue
        row_tokens = set((row.tokens or "").split())
        if not row_tokens:
            continue
        overlap = target_tokens & row_tokens
        if not overlap:
            continue
        score = round(len(overlap) / max(1, len(target_tokens)) * 100, 2)
        scored.append((score, row, sorted(overlap)))
    scored.sort(key=lambda item: (-item[0], item[1].name))
    return [
        {
            "atom_id": row.atom_id,
            "code": row.code,
            "name": row.name,
            "statement": row.statement,
            "module_path": row.module_path,
            "similarity": score,
            "matched_terms": matched,
        }
        for score, row, matched in scored[:limit]
    ]


def _value_counts(values: Any) -> list[dict[str, Any]]:
    return [{"value": value, "count": count} for value, count in values.most_common()]


def facets(session: Session, tenant_id: str, *, include_drafts: bool = False) -> dict[str, Any]:
    statement = select(AtomSearch).where(AtomSearch.tenant_id == tenant_id)
    if not include_drafts:
        statement = statement.where(col(AtomSearch.status).in_(["published", "deprecated"]))
    rows = list(session.exec(statement).all())

    counts = _facet_counts(rows)
    families = (
        {
            family.id: family
            for family in session.exec(
                select(AtomFamily).where(col(AtomFamily.id).in_(list(counts["families"].keys())))
            ).all()
        }
        if counts["families"]
        else {}
    )
    return {
        "total": len(rows),
        "families": [
            {
                "id": family_id,
                "code": families[family_id].code if family_id in families else "",
                "name": families[family_id].name if family_id in families else family_id,
                "count": count,
            }
            for family_id, count in counts["families"].most_common()
        ],
        "terminals": _value_counts(counts["terminals"]),
        "roles": _value_counts(counts["roles"]),
        "domains": _value_counts(counts["domains"]),
        "capabilities": _value_counts(counts["capabilities"]),
        "subcapabilities": _value_counts(counts["subcapabilities"]),
        "industries": _value_counts(counts["industries"]),
        "requirement_types": _value_counts(counts["requirement_types"]),
    }
