"""Agent 建议采纳率统计（只读）：按提示词版本 / 周 / 项目，以及去重修复前后两段。"""

from __future__ import annotations

import argparse
import json

from sqlmodel import Session, select

from app.core.db import engine
from app.models import Tenant
from app.services import adoption_stats


def _tenant_id(session: Session, code: str) -> str:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant.id


def stats_command(args) -> None:
    with Session(engine) as session:
        tenant_id = _tenant_id(session, args.tenant_code)
        report = adoption_stats.compute_adoption_with_cutoff(session, tenant_id)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent 装配建议采纳率统计（只读）")
    sub = parser.add_subparsers(dest="command", required=True)
    stats = sub.add_parser("stats", help="输出按版本/周/项目的采纳率、重提数与零候选占比")
    stats.add_argument("--tenant-code", default="default")
    stats.set_defaults(func=stats_command)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
