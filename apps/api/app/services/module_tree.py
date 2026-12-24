from __future__ import annotations

from collections import Counter
from typing import Any

from sqlmodel import Session, col, select

from app.models import Atom, AtomFamily

ROOT_MODULES: list[tuple[str, str, int]] = [
    ("MOD-CONTENT", "内容与运营", 10),
    ("MOD-CRM", "客户与增长", 20),
    ("MOD-DATA", "数据与智能", 30),
    ("MOD-FUL", "履约与售后", 40),
    ("MOD-HR", "组织与人力", 50),
    ("MOD-IAM", "账号与权限", 60),
    ("MOD-IND", "行业专属", 70),
    ("MOD-INT", "系统与集成", 80),
    ("MOD-PAY", "支付与结算", 90),
    ("MOD-TRD", "商品与交易", 100),
]

# Seed capability families are legacy clusters; map the ones with an obvious
# business module to the v2 module tree without changing their identity.
SEED_MODULE_MAP = {
    "FAM-AUTH-LOGIN": "FAM-V2-IAM-003",
    "FAM-AUTH-ACCOUNT": "FAM-V2-IAM-002",
    "FAM-ACCOUNT-PROFILE": "FAM-V2-IAM-006",
    "FAM-IAM": "FAM-V2-IAM-004",
    "FAM-AUDIT": "FAM-V2-INT-004",
    "FAM-CONTENT": "FAM-V2-CNT-003",
    "FAM-ENGAGE": "FAM-V2-CNT-001",
    "FAM-OPS": "FAM-V2-CNT-006",
    "FAM-FILE": "FAM-V2-INT-003",
    "FAM-GOODS": "FAM-V2-TRD-002",
    "FAM-ORDER": "FAM-V2-TRD-004",
    "FAM-PAY": "FAM-V2-PAY-003",
    "FAM-FULFILL": "FAM-V2-FUL-003",
    "FAM-SETTLE": "FAM-V2-PAY-004",
    "FAM-MEMBER": "FAM-V2-CRM-001",
    "FAM-BIZ": "FAM-V2-INT-001",
    "FAM-DATA": "FAM-V2-DAT-001",
    "FAM-BOOKING": "FAM-V2-FUL-005",
    "FAM-EDU": "FAM-V2-IND-002",
    "FAM-STORE": "FAM-V2-TRD-007",
    "FAM-MED": "FAM-V2-IND-001",
}


def _ensure_roots(session: Session, tenant_id: str, stats: Counter[str]) -> dict[str, AtomFamily]:
    """创建 10 个业务域根节点；已存在则就地补齐业务域字段。"""
    roots: dict[str, AtomFamily] = {}
    for code, name, sort_order in ROOT_MODULES:
        root = session.exec(
            select(AtomFamily).where(
                AtomFamily.tenant_id == tenant_id,
                AtomFamily.code == code,
            )
        ).first()
        if root is None:
            root = AtomFamily(
                tenant_id=tenant_id,
                code=code,
                name=name,
                module_path=name,
                description=f"{name}业务域",
                kind="business_module",
                sort_order=sort_order,
                path=name,
                is_navigable=True,
            )
            session.add(root)
            session.flush()
            stats["roots_created"] += 1
        else:
            root.kind = "business_module"
            root.path = root.path or name
            root.is_navigable = True
            stats["roots_existing"] += 1
        roots[name] = root
    return roots


def _link_families(
    session: Session,
    tenant_id: str,
    roots: dict[str, AtomFamily],
    stats: Counter[str],
) -> dict[str, AtomFamily]:
    """FAM-V2 family 挂到业务域根；遗留 family 标记为 legacy 且不再导航。"""
    families = list(session.exec(select(AtomFamily).where(AtomFamily.tenant_id == tenant_id)).all())
    root_ids = {root.id for root in roots.values()}
    module_by_code: dict[str, AtomFamily] = {}
    for family in families:
        if family.id in root_ids:
            continue
        if not family.code.startswith("FAM-V2-"):
            family.kind = "legacy_capability_family"
            family.is_navigable = False
            family.path = family.path or family.module_path
            session.add(family)
            stats["legacy_marked"] += 1
            continue
        domain = family.module_path.split("/", 1)[0]
        root = roots.get(domain)
        if root is None:
            stats["module_without_root"] += 1
            continue
        family.kind = "business_module"
        family.parent_id = root.id
        family.path = family.module_path
        family.is_navigable = True
        family.module_path = family.module_path
        session.add(family)
        module_by_code[family.code] = family
        stats["modules_linked"] += 1
    return module_by_code


def _order_children(
    session: Session,
    roots: dict[str, AtomFamily],
    module_by_code: dict[str, AtomFamily],
) -> None:
    for _code, name, sort_order in ROOT_MODULES:
        root = roots[name]
        children = [row for row in module_by_code.values() if row.parent_id == root.id]
        children.sort(key=lambda row: row.name)
        for child_index, child in enumerate(children):
            child.sort_order = child_index
            session.add(child)
        root.sort_order = sort_order
        session.add(root)


def _map_v2_atoms(
    session: Session,
    tenant_id: str,
    module_by_code: dict[str, AtomFamily],
    stats: Counter[str],
) -> None:
    # V2 atoms: module is exactly their v2 family.
    v2_atoms = list(
        session.exec(
            select(Atom).where(
                Atom.tenant_id == tenant_id,
                col(Atom.code).like("REQ-V2-%"),
            )
        ).all()
    )
    for atom in v2_atoms:
        if atom.family_id and atom.family_id in {m.id for m in module_by_code.values()}:
            if atom.module_id != atom.family_id:
                atom.module_id = atom.family_id
                session.add(atom)
                stats["v2_atoms_mapped"] += 1
        else:
            stats["v2_atoms_unmapped"] += 1


def _map_seed_atoms(
    session: Session,
    tenant_id: str,
    module_by_code: dict[str, AtomFamily],
    stats: Counter[str],
) -> None:
    # Seed atoms: map only obvious legacy-family to module pairs.
    seed_atoms = list(
        session.exec(
            select(Atom).where(
                Atom.tenant_id == tenant_id,
                col(Atom.code).not_like("REQ-V2-%"),
            )
        ).all()
    )
    for atom in seed_atoms:
        family = session.get(AtomFamily, atom.family_id) if atom.family_id else None
        target_code = SEED_MODULE_MAP.get(family.code) if family else None
        target = module_by_code.get(target_code) if target_code else None
        if target is not None:
            if atom.module_id != target.id:
                atom.module_id = target.id
                session.add(atom)
                stats["seed_atoms_mapped"] += 1
        else:
            stats["seed_atoms_unmapped"] += 1


def bootstrap_module_tree(session: Session, tenant_id: str) -> dict[str, Any]:
    stats: Counter[str] = Counter()
    roots = _ensure_roots(session, tenant_id, stats)
    module_by_code = _link_families(session, tenant_id, roots, stats)
    _order_children(session, roots, module_by_code)
    _map_v2_atoms(session, tenant_id, module_by_code, stats)
    _map_seed_atoms(session, tenant_id, module_by_code, stats)
    session.commit()
    return {
        "tenant_id": tenant_id,
        "roots": len(roots),
        "modules": len(module_by_code),
        **dict(stats),
    }
