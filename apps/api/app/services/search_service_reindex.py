from typing import Any

from sqlmodel import Session, col, select

from app.models import (
    Atom,
    AtomCapabilityBinding,
    AtomSearch,
    AtomVersion,
)
from app.models.base import utcnow
from app.services.atom_quality import quality_checks
from app.services.atom_query_service import search_documents
from app.services.tokenizer import token_string


def _upsert_search_row(
    session: Session,
    atom: Atom,
    atom_id: str,
    doc: dict[str, Any],
    *,
    search_text: str,
    search_status: str,
    template_ids: list[str],
    object_type: str | None,
    v2: dict[str, Any],
    scope: Any,
) -> AtomSearch:
    row = session.get(AtomSearch, atom_id)
    if row is None:
        row = AtomSearch(
            tenant_id=atom.tenant_id,
            atom_id=atom_id,
            version_id=doc["version_id"],
            code=doc["code"],
            name=doc["name"],
            aliases=doc["aliases"],
            tags=atom.tags,
            module_path=doc["module_path"],
            family_id=atom.family_id,
            module_id=atom.module_id,
            capability_template_ids=template_ids,
            object_type=object_type,
            quality_score=atom.quality_score,
            domain_tags=[doc["domain"]] if doc.get("domain") else [],
            capability=v2.get("capability"),
            subcapability=v2.get("subcapability"),
            industry=v2.get("industry"),
            requirement_type=v2.get("requirement_type"),
            terminals=scope.get("terminals", []) if isinstance(scope, dict) else [],
            roles=scope.get("roles", []) if isinstance(scope, dict) else [],
            statement=doc["statement"],
            variant_labels=doc["variant_labels"],
            status=search_status,
            search_text=search_text,
            tokens=token_string(search_text),
        )
    else:
        row.version_id = doc["version_id"]
        row.tenant_id = atom.tenant_id
        row.code = doc["code"]
        row.name = doc["name"]
        row.aliases = doc["aliases"]
        row.tags = atom.tags
        row.module_path = doc["module_path"]
        row.family_id = atom.family_id
        row.module_id = atom.module_id
        row.capability_template_ids = template_ids
        row.object_type = object_type
        row.quality_score = atom.quality_score
        row.domain_tags = [doc["domain"]] if doc.get("domain") else []
        row.capability = v2.get("capability")
        row.subcapability = v2.get("subcapability")
        row.industry = v2.get("industry")
        row.requirement_type = v2.get("requirement_type")
        row.terminals = scope.get("terminals", []) if isinstance(scope, dict) else []
        row.roles = scope.get("roles", []) if isinstance(scope, dict) else []
        row.statement = doc["statement"]
        row.variant_labels = doc["variant_labels"]
        row.status = search_status
        row.search_text = search_text
        row.tokens = token_string(search_text)
        row.updated_at = utcnow()
    session.add(row)
    session.flush()
    return row


def reindex_atom(session: Session, atom_id: str) -> AtomSearch | None:
    atom = session.get(Atom, atom_id)
    if atom is None:
        raise ValueError(f"atom not found: {atom_id}")
    docs = search_documents(session, atom_id)
    if not docs:
        row = session.get(AtomSearch, atom_id)
        if row is not None:
            session.delete(row)
        return None

    doc = docs[0]
    version = session.get(AtomVersion, doc["version_id"])
    search_status = atom.status
    if version is not None and version.status == "published" and atom.status == "published":
        search_status = "published"
    v2 = (version.content or {}).get("v2", {}) if version is not None else {}
    if not isinstance(v2, dict):
        v2 = {}

    search_text = " ".join(
        [
            doc["code"],
            doc["name"],
            " ".join(str(alias) for alias in doc["aliases"]),
            " ".join(str(tag) for tag in atom.tags),
            doc["module_path"],
            doc.get("domain") or "",
            doc["statement"],
            " ".join(str(rule) for rule in doc["rules"]),
            " ".join(str(item) for item in doc["exclusions"]),
            " ".join(doc["variant_labels"]),
        ]
    )
    scope = version.scope if version else {}
    if version is not None:
        atom.quality_score, _ = quality_checks(session, atom, version)
        session.add(atom)
    bindings = list(
        session.exec(
            select(AtomCapabilityBinding)
            .where(
                AtomCapabilityBinding.atom_id == atom_id,
                col(AtomCapabilityBinding.status).in_(["proposed", "active"]),
            )
            .order_by(
                col(AtomCapabilityBinding.is_primary).desc(),
                col(AtomCapabilityBinding.confidence).desc(),
            )
        ).all()
    )
    template_ids = list(dict.fromkeys(binding.template_id for binding in bindings))
    object_type = next((binding.object_type for binding in bindings if binding.object_type), None)
    row = _upsert_search_row(
        session,
        atom,
        atom_id,
        doc,
        search_text=search_text,
        search_status=search_status,
        template_ids=template_ids,
        object_type=object_type,
        v2=v2,
        scope=scope,
    )
    return row


def reindex_all(session: Session) -> int:
    atoms = session.exec(select(Atom)).all()
    for atom in atoms:
        reindex_atom(session, atom.id)
    session.commit()
    return len(atoms)
