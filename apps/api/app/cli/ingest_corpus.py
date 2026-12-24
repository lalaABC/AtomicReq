from __future__ import annotations

import argparse
from pathlib import Path

from sqlmodel import Session

from app.cli.ingest_corpus_helpers import ensure_project, ingest_file, is_candidate_path
from app.core.actor import Actor
from app.core.config import settings
from app.core.db import create_all, engine
from app.core.tenancy import ensure_default_tenant, init_db

ACTOR = Actor(user_id="ingest", tenant_id="", role="admin", name="Corpus Ingest")


def ingest(
    root: Path,
    *,
    limit: int = 30,
    project_code: str = "CORPUS-IMPORT",
    dry_run: bool = False,
    candidates: bool = True,
) -> dict:
    create_all()
    summary = {
        "root": str(root),
        "files_seen": 0,
        "files_parsed": 0,
        "fragments": 0,
        "candidates": 0,
        "skipped_existing": 0,
        "unsupported": 0,
        "failed": 0,
        "errors": [],
    }
    with Session(engine) as session:
        init_db(session)
        tenant = ensure_default_tenant(session)
        global ACTOR
        ACTOR = Actor(user_id="ingest", tenant_id=tenant.id, role="admin", name="Corpus Ingest")
        project = ensure_project(session, root, project_code, dry_run, ACTOR)
        for path in sorted(root.rglob("*")):
            if summary["files_parsed"] >= limit:
                break
            if not is_candidate_path(path, root):
                continue
            ingest_file(
                session,
                path,
                project,
                summary,
                dry_run=dry_run,
                candidates=candidates,
                actor=ACTOR,
            )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a small slice of the corpus")
    parser.add_argument("--root", default=settings.CORPUS_ROOT)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--project-code", default="CORPUS-IMPORT")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-candidates", action="store_true")
    args = parser.parse_args()

    summary = ingest(
        Path(args.root).expanduser(),
        limit=args.limit,
        project_code=args.project_code,
        dry_run=args.dry_run,
        candidates=not args.no_candidates,
    )
    import json

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
