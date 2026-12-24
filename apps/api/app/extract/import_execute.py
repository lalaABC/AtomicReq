"""Execute the v2 atom import plan.

Default is a dry run.  ``--apply`` writes the plan to PostgreSQL in one
transaction:

1. atom_family
2. atom (draft)
3. atom_version (draft, 0.1.0)
4. variant_option
5. atom.current_version_id

Source provenance is intentionally omitted from stored content.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from psycopg import connect
from psycopg.types.json import Jsonb


def _dsn_from_env() -> str:
    """连接串只从环境变量 DATABASE_URL 读（即 apps/api/.env 里那一份），不再硬编码凭据。"""
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit(
            "未配置 DATABASE_URL：请在 apps/api/.env 里设置，或用 --dsn 显式指定连接串。"
        )
    # psycopg 直连不认 SQLAlchemy 的 +psycopg 方言后缀
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


OWNER = "extract-v2"


def _stable_id(prefix: str, value: str, width: int = 20) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:width]
    return f"{prefix}_{digest}"


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _complexity(estimate: dict[str, Any]) -> str:
    total = sum(float(value or 0) for value in estimate.values())
    if total <= 16:
        return "simple"
    if total <= 40:
        return "medium"
    return "complex"


def _tags(atom: dict[str, str]) -> list[str]:
    values = [
        atom.get("业务域", ""),
        atom.get("能力域", ""),
        atom.get("能力子域", ""),
        atom.get("行业", ""),
        atom.get("需求类型", ""),
    ]
    return list(dict.fromkeys(value for value in values if value))


def prepare(plan_dir: Path) -> dict[str, Any]:
    atoms = _load_csv(plan_dir / "import_atoms.csv")
    families = _load_csv(plan_dir / "import_families.csv")
    versions = _load_jsonl(plan_dir / "import_versions.jsonl")
    variants = _load_jsonl(plan_dir / "import_variants.jsonl")

    atom_codes = {row["原子编码"] for row in atoms}
    family_codes = {row["族编码"] for row in families}
    if len(atom_codes) != len(atoms):
        raise ValueError("duplicate atom codes")
    if len(family_codes) != len(families):
        raise ValueError("duplicate family codes")
    unknown_version_atoms = {
        row["atom_code"] for row in versions if row["atom_code"] not in atom_codes
    }
    unknown_variant_atoms = {
        row["atom_code"] for row in variants if row["atom_code"] not in atom_codes
    }
    if unknown_version_atoms or unknown_variant_atoms:
        raise ValueError("version/variant references unknown atom codes")
    variant_keys = Counter((row["atom_code"], row["key"]) for row in variants)
    duplicate_variants = [key for key, count in variant_keys.items() if count > 1]
    if duplicate_variants:
        raise ValueError(f"duplicate variant options: {duplicate_variants[:5]}")

    version_by_atom = {row["atom_code"]: row for row in versions}
    if set(version_by_atom) != atom_codes:
        raise ValueError("each atom must have exactly one version")
    return {
        "atoms": atoms,
        "families": families,
        "versions": versions,
        "variants": variants,
        "version_by_atom": version_by_atom,
    }


def execute(plan_dir: Path, apply: bool, dsn: str | None = None) -> dict[str, Any]:
    plan = prepare(plan_dir)
    atoms = plan["atoms"]
    families = plan["families"]
    versions = plan["versions"]
    variants = plan["variants"]
    summary = {
        "atoms": len(atoms),
        "families": len(families),
        "versions": len(versions),
        "variants": len(variants),
        "foundation": sum(1 for row in atoms if row["复核状态"] == "基石"),
        "general": sum(1 for row in atoms if row["复核状态"] == "通用"),
        "applied": False,
        "database_writes": 0,
    }
    if not apply:
        return summary

    with connect(dsn or _dsn_from_env()) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM tenant ORDER BY created_at LIMIT 1")
            row = cursor.fetchone()
            if not row:
                raise RuntimeError("no tenant found")
            tenant_id = row[0]
            cursor.execute(
                "SELECT count(*) FROM atom WHERE code LIKE 'REQ-V2-%' "
                "UNION ALL SELECT count(*) FROM atom_family WHERE code LIKE 'FAM-V2-%'"
            )
            existing = cursor.fetchall()
            if any(count for (count,) in existing):
                raise RuntimeError("V2 codes already exist; refusing to duplicate")

        family_ids: dict[str, str] = {}
        atom_ids: dict[str, str] = {}
        version_ids: dict[str, str] = {}
        with connection.transaction():
            with connection.cursor() as cursor:
                for row in families:
                    code = row["族编码"]
                    family_id = _stable_id("fam", code)
                    family_ids[code] = family_id
                    cursor.execute(
                        """
                        INSERT INTO atom_family
                            (tenant_id, id, code, name, module_path, description,
                             status, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s, 'active', now())
                        """,
                        (
                            tenant_id,
                            family_id,
                            code,
                            row["族名称"],
                            row["模块路径"],
                            f"v2 capability family: {row['业务域']} / {row['族名称']}",
                        ),
                    )
                for row in atoms:
                    code = row["原子编码"]
                    atom_id = _stable_id("atm", code)
                    atom_ids[code] = atom_id
                    estimate = json.loads(row.get("五维工时") or "{}")
                    tags = _tags(row)
                    cursor.execute(
                        """
                        INSERT INTO atom
                            (tenant_id, id, code, name, aliases, tags, owner_id, family_id,
                             domain, module_path, reuse_scope, stability, complexity,
                             quality_score, status, current_version_id, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                %s, 'draft', NULL, now(), now())
                        """,
                        (
                            tenant_id,
                            atom_id,
                            code,
                            row["原子名称"],
                            Jsonb([row["族名称"]]),
                            Jsonb(tags),
                            OWNER,
                            family_ids[row["族编码"]],
                            row["业务域"],
                            row["模块路径"],
                            row["复用范围"] or "generic",
                            "stable" if row["复核状态"] == "基石" else "evolving",
                            _complexity(estimate),
                            float(row.get("质量分") or 0),
                        ),
                    )
                for version in versions:
                    atom_code = version["atom_code"]
                    atom_id = atom_ids[atom_code]
                    version_id = _stable_id("atv", f"{atom_code}|{version['semver']}")
                    version_ids[atom_code] = version_id
                    content = dict(version.get("content") or {})
                    content.pop("evidence", None)
                    cursor.execute(
                        """
                        INSERT INTO atom_version
                            (tenant_id, id, atom_id, semver, status, statement, scope,
                             content, rules, exclusions, estimate, acceptance,
                             content_hash, supersedes_id, published_at, published_by,
                             created_by, created_at)
                        VALUES (%s, %s, %s, %s, 'draft', %s, %s, %s, %s, %s, %s, %s,
                                %s, NULL, NULL, NULL, %s, now())
                        """,
                        (
                            tenant_id,
                            version_id,
                            atom_id,
                            version["semver"],
                            version["statement"],
                            Jsonb(version.get("scope") or {}),
                            Jsonb(content),
                            Jsonb(version.get("rules") or []),
                            Jsonb(version.get("exclusions") or []),
                            Jsonb(version.get("estimate") or {}),
                            Jsonb(version.get("acceptance") or []),
                            version["content_hash"],
                            OWNER,
                        ),
                    )
                for variant in variants:
                    atom_code = variant["atom_code"]
                    version_id = version_ids[atom_code]
                    variant_id = _stable_id("var", f"{atom_code}|{variant['key']}")
                    cursor.execute(
                        """
                        INSERT INTO variant_option
                            (id, atom_version_id, key, name, type, required,
                             default_value, options, rules, estimate_delta,
                             acceptance_delta, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                        """,
                        (
                            variant_id,
                            version_id,
                            variant["key"],
                            variant["name"],
                            variant["type"],
                            bool(variant.get("required")),
                            Jsonb(variant.get("default_value")),
                            Jsonb(variant.get("options") or []),
                            Jsonb(variant.get("rules") or {}),
                            Jsonb(variant.get("estimate_delta") or {}),
                            Jsonb(variant.get("acceptance_delta") or []),
                        ),
                    )
                cursor.executemany(
                    "UPDATE atom SET current_version_id = %s, updated_at = now() WHERE id = %s",
                    [(version_ids[code], atom_ids[code]) for code in atom_ids],
                )
        summary["applied"] = True
        summary["database_writes"] = len(families) + len(atoms) + len(versions) + len(variants)
        summary["tenant_id"] = tenant_id
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute v2 atom import plan")
    parser.add_argument("--plan", default="var/extract/full/import_plan")
    parser.add_argument(
        "--dsn",
        default=None,
        help="连接串；省略时读环境变量 DATABASE_URL（apps/api/.env 里那一份）",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            execute(Path(args.plan), args.apply, args.dsn),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
