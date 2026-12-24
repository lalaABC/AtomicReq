"""原子的列表查询与搜索投影文档。

从 atom_service 拆出（行数与职责治理）：只读查询与搜索文档扁平化，
供列表接口与 search_service 使用。
"""

from typing import Any

from sqlalchemy import or_
from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import Atom, AtomVersion, VariantOption
from app.services.atom_version_service import latest_published_version
from app.services.tokenizer import token_string


def list_atoms(
    session: Session,
    *,
    tenant_id: str,
    q: str | None = None,
    status: str | None = None,
    module_path: str | None = None,
    domain: str | None = None,
    family_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[Atom]]:
    statement = select(Atom).where(Atom.tenant_id == tenant_id)
    if status:
        statement = statement.where(Atom.status == status)
    if family_id:
        statement = statement.where(Atom.family_id == family_id)
    if module_path:
        statement = statement.where(Atom.module_path.startswith(module_path))
    if domain:
        statement = statement.where(Atom.domain == domain)
    if q:
        like = f"%{q}%"
        fields = (Atom.name, Atom.code, Atom.module_path)
        statement = statement.where(or_(*(col(f).like(like) for f in fields)))
    rows = list(session.exec(statement.order_by(col(Atom.updated_at).desc())).all())
    total = len(rows)
    return total, rows[offset : offset + limit]


def search_documents(session: Session, atom_id: str) -> list[dict[str, Any]]:
    """Flattened text used by the search projection."""
    atom = session.get(Atom, atom_id)
    if atom is None:
        raise not_found("atom", atom_id)
    version = latest_published_version(session, atom_id)
    if version is None:
        version = (
            session.get(AtomVersion, atom.current_version_id) if atom.current_version_id else None
        )
    if version is None:
        return []
    options = session.exec(
        select(VariantOption).where(VariantOption.atom_version_id == version.id)
    ).all()
    return [
        {
            "atom_id": atom.id,
            "version_id": version.id,
            "code": atom.code,
            "name": atom.name,
            "aliases": atom.aliases,
            "module_path": atom.module_path,
            "domain": atom.domain,
            "statement": version.statement,
            "rules": version.rules,
            "exclusions": version.exclusions,
            "acceptance": version.acceptance,
            "variant_labels": [option.name for option in options],
            "tokens": token_string(
                " ".join(
                    [
                        atom.code,
                        atom.name,
                        " ".join(str(alias) for alias in atom.aliases),
                        atom.module_path,
                        atom.domain or "",
                        version.statement,
                        " ".join(str(rule) for rule in version.rules),
                        " ".join(str(item) for item in version.exclusions),
                        " ".join(option.name for option in options),
                    ]
                )
            ),
        }
    ]
