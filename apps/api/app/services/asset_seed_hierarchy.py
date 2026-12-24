"""Idempotent cold-start seeder for L1 Industry Solutions and L2 Module Variants.

Seeds 3 realistic industry solutions and 6 L2 module variants backed by published
L3 standard features (creating missing standard features automatically if absent)
and bound to seeded Business Rules (RL) and Business Processes (FL).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, select

from app.core.actor import ROLE_ADMIN, Actor
from app.models import (
    Atom,
    AtomVersion,
    BusinessProcess,
    BusinessRule,
    IndustrySolution,
    ModuleVariant,
    ModuleVariantItem,
    SolutionModuleBinding,
)
from app.services import asset_seed_service
from app.services.asset_seed_hierarchy_data_cold_chain import SEED_ATOMS_COLD_CHAIN
from app.services.asset_seed_hierarchy_data_collaboration import SEED_ATOMS_COLLABORATION
from app.services.asset_seed_hierarchy_data_retail import SEED_ATOMS_RETAIL
from app.services.asset_seed_hierarchy_data_variants import SEED_MODULE_VARIANTS, SEED_SOLUTIONS
from app.services.atom_version_service import (
    latest_published_version,
    sync_acceptance,
    version_payload,
)
from app.services.common import canonical_hash, normalize_estimate
from app.services.search_service_reindex import reindex_atom

SEED_ATOMS: list[dict[str, Any]] = [
    *SEED_ATOMS_RETAIL,
    *SEED_ATOMS_COLD_CHAIN,
    *SEED_ATOMS_COLLABORATION,
]


def _ensure_published_atom(
    session: Session,
    tenant_id: str,
    actor: Actor,
    spec: dict[str, Any],
) -> tuple[Atom, AtomVersion, bool]:
    """Ensure a published L3 standard feature exists; return (atom, version, created)."""
    code = spec["code"].strip().upper()
    existing = session.exec(
        select(Atom).where(Atom.tenant_id == tenant_id, Atom.code == code)
    ).first()
    now = datetime.now(UTC)

    if existing is not None:
        version = latest_published_version(session, existing.id)
        if version is None and existing.current_version_id:
            version = session.get(AtomVersion, existing.current_version_id)
        if version is None:
            version = AtomVersion(
                tenant_id=tenant_id,
                atom_id=existing.id,
                semver="1.0.0",
                status="published",
                statement=spec["statement"],
                scope={"terminals": spec["terminals"], "roles": spec["roles"]},
                content={},
                rules=[],
                exclusions=[],
                estimate=normalize_estimate(spec["estimate"]),
                acceptance=spec["acceptance"],
                content_hash="",
                published_at=now,
                published_by=actor.id,
                created_by=actor.id,
                created_at=now,
            )
            version.content_hash = canonical_hash(version_payload(version))
            session.add(version)
            session.flush()
            existing.current_version_id = version.id
            existing.status = "published"
            session.add(existing)
            sync_acceptance(session, version, spec["acceptance"])
            reindex_atom(session, existing.id)
        return existing, version, False

    atom = Atom(
        tenant_id=tenant_id,
        code=code,
        name=spec["name"],
        aliases=[],
        tags=[spec["domain"], "冷启动标准资产"],
        owner_id=actor.id,
        domain=spec["domain"],
        module_path=spec["module_path"],
        reuse_scope="industry",
        stability="stable",
        complexity="medium",
        quality_score=90.0,
        status="published",
        created_at=now,
        updated_at=now,
    )
    session.add(atom)
    session.flush()

    version = AtomVersion(
        tenant_id=tenant_id,
        atom_id=atom.id,
        semver="1.0.0",
        status="published",
        statement=spec["statement"],
        scope={"terminals": spec["terminals"], "roles": spec["roles"]},
        content={},
        rules=[],
        exclusions=[],
        estimate=normalize_estimate(spec["estimate"]),
        acceptance=spec["acceptance"],
        content_hash="",
        published_at=now,
        published_by=actor.id,
        created_by=actor.id,
        created_at=now,
    )
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)
    session.flush()

    atom.current_version_id = version.id
    session.add(atom)
    sync_acceptance(session, version, spec["acceptance"])
    reindex_atom(session, atom.id)
    return atom, version, True


def _seed_variants(
    session: Session,
    tenant_id: str,
    atom_map: dict[str, tuple[Atom, AtomVersion]],
    now: datetime,
) -> tuple[dict[str, ModuleVariant], int, int, int]:
    created = existing = items_created = 0
    variants: dict[str, ModuleVariant] = {}
    for spec in SEED_MODULE_VARIANTS:
        code = spec["code"].strip().upper()
        variant = session.exec(
            select(ModuleVariant).where(
                ModuleVariant.tenant_id == tenant_id, ModuleVariant.code == code
            )
        ).first()
        if variant is None:
            variant = ModuleVariant(
                tenant_id=tenant_id,
                code=code,
                name=spec["name"],
                diff_note=spec["diff_note"],
                tech_stack=list(spec["tech_stack"]),
                status="active",
                created_at=now,
                updated_at=now,
            )
            session.add(variant)
            session.flush()
            created += 1
        else:
            existing += 1
        variants[code] = variant
        for atom_code, group, mode, order in spec["items"]:
            atom, version = atom_map[atom_code]
            item = session.exec(
                select(ModuleVariantItem).where(
                    ModuleVariantItem.module_variant_id == variant.id,
                    ModuleVariantItem.atom_id == atom.id,
                )
            ).first()
            if item is None:
                session.add(
                    ModuleVariantItem(
                        tenant_id=tenant_id,
                        module_variant_id=variant.id,
                        atom_id=atom.id,
                        atom_version_id=version.id,
                        feature_group=group,
                        requirement_mode=mode,
                        sort_order=order,
                    )
                )
                items_created += 1
    session.flush()
    return variants, created, existing, items_created


def _seed_solutions(
    session: Session,
    tenant_id: str,
    variants: dict[str, ModuleVariant],
    rules: dict[str, str],
    processes: dict[str, str],
    fallback_rules: list[str],
    fallback_flows: list[str],
    now: datetime,
) -> tuple[dict[str, str], int, int, int]:
    created = existing = bindings = 0
    solution_ids: dict[str, str] = {}
    for spec in SEED_SOLUTIONS:
        code = spec["code"].strip().upper()
        rule_ids = [
            rules[key] for key in spec.get("rule_codes", []) if key in rules
        ] or fallback_rules
        flow_ids = [
            processes[key] for key in spec.get("process_codes", []) if key in processes
        ] or fallback_flows
        solution = session.exec(
            select(IndustrySolution).where(
                IndustrySolution.tenant_id == tenant_id, IndustrySolution.code == code
            )
        ).first()
        if solution is None:
            solution = IndustrySolution(
                tenant_id=tenant_id,
                industry_name=spec["industry_name"],
                code=code,
                name=spec["name"],
                description=spec["description"],
                terminals=list(spec["terminals"]),
                tech_stack=dict(spec["tech_stack"]),
                disabled_atom_codes=list(spec["disabled_atom_codes"]),
                rule_ids=rule_ids,
                flow_ids=flow_ids,
                status="active",
                created_at=now,
                updated_at=now,
            )
            session.add(solution)
            session.flush()
            created += 1
        else:
            existing += 1
        solution_ids[code] = solution.id
        for index, variant_code in enumerate(spec["module_variant_codes"], start=1):
            variant = variants[variant_code]
            binding = session.exec(
                select(SolutionModuleBinding).where(
                    SolutionModuleBinding.solution_id == solution.id,
                    SolutionModuleBinding.module_variant_id == variant.id,
                )
            ).first()
            if binding is None:
                session.add(
                    SolutionModuleBinding(
                        tenant_id=tenant_id,
                        solution_id=solution.id,
                        module_variant_id=variant.id,
                        sort_order=index * 10,
                    )
                )
                bindings += 1
    return solution_ids, created, existing, bindings


def seed_asset_hierarchy(
    session: Session,
    tenant_id: str,
    *,
    actor: Actor | None = None,
) -> dict[str, Any]:
    """Idempotently seed 3 L1 Industry Solutions + 6 L2 Module Variants + backing L3 atoms."""
    effective_actor = actor or Actor(
        user_id="seed-hierarchy",
        tenant_id=tenant_id,
        role=ROLE_ADMIN,
        name="Hierarchy Seeder",
    )
    # 1. Ensure default RL / FL assets exist so solutions can bind real rule_ids / flow_ids.
    asset_seed_service.ensure_default_rules(session, tenant_id, actor_id=effective_actor.id)
    asset_seed_service.ensure_default_processes(session, tenant_id, actor_id=effective_actor.id)
    rules_by_code = {
        row.code: row.id
        for row in session.exec(
            select(BusinessRule).where(BusinessRule.tenant_id == tenant_id)
        ).all()
    }
    processes_by_code = {
        row.code: row.id
        for row in session.exec(
            select(BusinessProcess).where(BusinessProcess.tenant_id == tenant_id)
        ).all()
    }
    fallback_rule_ids = list(rules_by_code.values())[:2]
    fallback_flow_ids = list(processes_by_code.values())[:1]
    # 2. Ensure backing published L3 standard features exist.
    atoms_created = 0
    atoms_existing = 0
    atom_map: dict[str, tuple[Atom, AtomVersion]] = {}
    for spec in SEED_ATOMS:
        atom, version, created = _ensure_published_atom(session, tenant_id, effective_actor, spec)
        atom_map[atom.code] = (atom, version)
        if created:
            atoms_created += 1
        else:
            atoms_existing += 1

    now = datetime.now(UTC)
    mv_map, mv_created, mv_existing, mv_items_created = _seed_variants(
        session, tenant_id, atom_map, now
    )
    solution_ids, sol_created, sol_existing, bindings_created = _seed_solutions(
        session,
        tenant_id,
        mv_map,
        rules_by_code,
        processes_by_code,
        fallback_rule_ids,
        fallback_flow_ids,
        now,
    )
    session.commit()
    return {
        "tenant_id": tenant_id,
        "atoms_created": atoms_created,
        "atoms_existing": atoms_existing,
        "module_variants_created": mv_created,
        "module_variants_existing": mv_existing,
        "module_variant_items_created": mv_items_created,
        "solutions_created": sol_created,
        "solutions_existing": sol_existing,
        "bindings_created": bindings_created,
        "solution_ids": solution_ids,
    }
