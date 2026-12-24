"""Build a read-only import plan for the v2 clean atoms.

The plan maps each usable atom to Atom / AtomVersion / VariantOption /
AtomFamily and checks conflicts against the existing catalog.  It never writes
to PostgreSQL.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from app.extract.import_plan_helpers import (
    _atom_name,
    _complexity,
    _match,
    _norm,
    build_rows,
)

__all__ = ["build_plan", "_atom_name", "_complexity", "_match"]

_JSON_FIELDS = ("五维工时", "验收准则", "变体维度")


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _existing_matches(catalog: dict[str, Any]) -> list[dict[str, str]]:
    matches = []
    for atom in catalog.get("atoms", []):
        versions = atom.get("versions") or [{}]
        matches.append(
            {
                "code": atom.get("code", ""),
                "name": atom.get("name", ""),
                "statement": versions[0].get("statement", ""),
                "name_norm": _norm(atom.get("name", "")),
                "statement_norm": _norm(versions[0].get("statement", "")),
            }
        )
    return matches


def build_plan(
    clean_path: Path,
    families_path: Path,
    catalog_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    clean = _load_csv(clean_path)
    family_rows = {row["族ID"]: row for row in _load_csv(families_path)}
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    existing = _existing_matches(catalog)

    rows = build_rows(clean, family_rows, existing)
    family_codes = rows["family_codes"]
    atoms = rows["atoms"]
    versions = rows["versions"]
    variants = rows["variants"]
    conflicts = rows["conflicts"]
    invalid = rows["invalid"]

    families = [
        {
            "族编码": code,
            "族名称": capability,
            "模块路径": f"{domain}/{capability}",
            "业务域": domain,
            "原子数": sum(1 for atom in atoms if atom["族编码"] == code),
        }
        for (domain, capability), code in sorted(family_codes.items(), key=lambda item: item[1])
    ]

    out_dir.mkdir(parents=True, exist_ok=True)

    def write_csv(name: str, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
        with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            writer.writerows(rows)

    atom_fields = list(atoms[0].keys()) if atoms else []
    write_csv("import_atoms.csv", atom_fields, atoms)
    write_csv(
        "import_families.csv",
        ["族编码", "族名称", "模块路径", "业务域", "原子数"],
        families,
    )
    write_csv(
        "import_conflicts.csv",
        ["atom_code", "name", "statement", "existing_code", "score", "suggested_action"],
        conflicts,
    )
    with (out_dir / "import_versions.jsonl").open("w", encoding="utf-8") as handle:
        for row in versions:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (out_dir / "import_variants.jsonl").open("w", encoding="utf-8") as handle:
        for row in variants:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    valid_atoms = len(atoms) - len({item["族ID"] for item in invalid})
    manifest = {
        "planned_atoms": len(atoms),
        "foundation": sum(1 for atom in atoms if atom["复核状态"] == "基石"),
        "general": sum(1 for atom in atoms if atom["复核状态"] == "通用"),
        "families": len(families),
        "versions": len(versions),
        "variant_options": len(variants),
        "conflicts": len(conflicts),
        "invalid": len(invalid),
        "ready_for_import": max(0, valid_atoms),
        "requires_final_confirmation": True,
        "database_writes": 0,
        "policy": {
            "atom_status": "draft",
            "version_status": "draft",
            "semver": "0.1.0",
            "no_publish": True,
            "no_delete": True,
        },
        "invalid_samples": invalid[:20],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build read-only import plan")
    parser.add_argument(
        "--clean",
        default="var/extract/full/taxonomy_v2/clean_atoms_v2.csv",
    )
    parser.add_argument(
        "--families",
        default="var/extract/full/families/families_classified.csv",
    )
    parser.add_argument("--catalog", default="var/extract/full/catalog.json")
    parser.add_argument("--out", default="var/extract/full/import_plan")
    args = parser.parse_args()
    print(
        json.dumps(
            build_plan(
                Path(args.clean),
                Path(args.families),
                Path(args.catalog),
                Path(args.out),
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
