"""标准资产维护 AI 助手：结合真实四库库存与召回明细提供智能问答与入库草案建议。"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.actor import Actor
from app.prototype import paths
from app.services import (
    ai_concurrency,
    ai_config_service,
    ai_prompt_store,
    candidate_service,
    process_service,
    rule_service,
    search_service,
)
from app.services.ai_requirement_reply import classify_node_model_error
from app.services.asset_hierarchy_service_solutions import list_industry_solutions
from app.services.asset_hierarchy_service_variants import list_module_variants
from app.services.atom_query_service import list_atoms

ASSET_COPILOT_PERMS: frozenset[str] = frozenset(
    {"asset.edit", "promotion.review", "ai_hub.manage", "rbac.manage"}
)


def require_asset_copilot_actor(actor: Actor) -> None:
    """仅限管理员或具备资产维护/入库审阅权限的成员调用。"""
    if actor.role == "admin":
        return
    if any(perm in actor.permissions for perm in ASSET_COPILOT_PERMS):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "ASSET_COPILOT_FORBIDDEN",
            "message": "仅管理员或具备资产维护权限的成员可使用资产维护助手",
        },
    )


def _match_text(query: str, *fields: str | None) -> bool:
    q = query.strip().lower()
    if not q:
        return True
    tokens = [tok for tok in q.split() if tok]
    haystack = " ".join(str(f or "").lower() for f in fields)
    return any(tok in haystack for tok in tokens)


def _gather_inventory(
    session: Session, actor: Actor
) -> tuple[dict[str, int], dict[str, list[dict[str, Any]]]]:
    solutions = list_industry_solutions(session, actor.tenant_id)
    variants = list_module_variants(session, actor.tenant_id)
    atom_total, atoms_sample = list_atoms(session, tenant_id=actor.tenant_id, limit=12, offset=0)
    rules = rule_service.list_rules(session, actor.tenant_id)
    processes = process_service.list_processes(session, actor.tenant_id)
    pending_count, pending_rows = candidate_service.list_candidates(
        session, actor=actor, review_status="pending", limit=5, offset=0
    )

    summary = {
        "solution_count": len(solutions),
        "variant_count": len(variants),
        "atom_count": atom_total,
        "rule_count": len(rules),
        "process_count": len(processes),
        "pending_candidate_count": pending_count,
    }
    lists = {
        "solutions": solutions,
        "variants": variants,
        "atoms_sample": [
            {"id": a.id, "code": a.code, "name": a.name, "module_path": a.module_path}
            for a in atoms_sample
        ],
        "rules": rules,
        "processes": processes,
        "pending_candidates": [
            {
                "id": c.id,
                "statement": str((c.draft or {}).get("name") or c.statement or c.raw_text)[:80],
                "promotion_type": str((c.draft or {}).get("promotion_type") or c.req_type),
            }
            for c in pending_rows
        ],
    }
    return summary, lists


def get_summary(session: Session, actor: Actor) -> dict[str, Any]:
    require_asset_copilot_actor(actor)
    summary, lists = _gather_inventory(session, actor)
    return {
        "summary": summary,
        "recent_solutions": [
            {"id": s["id"], "code": s["code"], "name": s["name"], "status": s["status"]}
            for s in lists["solutions"][:4]
        ],
        "pending_candidates": lists["pending_candidates"],
    }


def _append_matched(
    items: list[dict[str, Any]],
    seen: set[str],
    *,
    query: str,
    rows: list[dict[str, Any]],
    item_type: str,
    fields_fn: Any,
    extra_fn: Any,
) -> None:
    for row in rows:
        code = str(row.get("code") or "").strip()
        if not code or code in seen:
            continue
        if not _match_text(query, *fields_fn(row)):
            continue
        seen.add(code)
        items.append(
            {
                "type": item_type,
                "id": str(row.get("id") or ""),
                "code": code,
                "name": str(row.get("name") or ""),
                "extra": extra_fn(row),
            }
        )


def _collect_context_items(
    session: Session,
    actor: Actor,
    query: str,
    lists: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    _append_matched(
        items,
        seen,
        query=query,
        rows=lists["solutions"][:12],
        item_type="solution",
        fields_fn=lambda r: (
            r["code"],
            r["name"],
            r.get("industry_name"),
            r.get("description"),
        ),
        extra_fn=lambda r: (
            f"{r.get('industry_name') or '通用'} · {r.get('module_count', 0)} 个模块"
        ),
    )
    _append_matched(
        items,
        seen,
        query=query,
        rows=lists["variants"][:12],
        item_type="module_variant",
        fields_fn=lambda r: (r["code"], r["name"], r.get("diff_note")),
        extra_fn=lambda r: f"{r.get('item_count', 0)} 项功能 · {r.get('total_hours', 0)}h",
    )
    _append_matched(
        items,
        seen,
        query=query,
        rows=lists["rules"][:12],
        item_type="rule",
        fields_fn=lambda r: (r["code"], r["name"], r.get("description")),
        extra_fn=lambda r: str(r.get("rule_type") or ""),
    )
    _append_matched(
        items,
        seen,
        query=query,
        rows=lists["processes"][:10],
        item_type="process",
        fields_fn=lambda r: (r["code"], r["name"], r.get("description")),
        extra_fn=lambda r: f"{r.get('step_count', 0)} 步流程",
    )

    _, hits, _ = search_service.search(
        session, tenant_id=actor.tenant_id, q=query, limit=8, include_drafts=True
    )
    for hit in hits:
        code = str(hit.get("code") or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        items.append(
            {
                "type": "atom",
                "id": str(hit.get("atom_id") or ""),
                "code": code,
                "name": str(hit.get("name") or ""),
                "extra": f"{hit.get('module_path') or ''} · {hit.get('estimate_total') or 0}h",
            }
        )

    if len(items) < 6:
        _append_matched(
            items,
            seen,
            query="",
            rows=lists["solutions"][:3],
            item_type="solution",
            fields_fn=lambda r: (r["code"],),
            extra_fn=lambda r: str(r.get("industry_name") or ""),
        )
        _append_matched(
            items,
            seen,
            query="",
            rows=lists["atoms_sample"][:4],
            item_type="atom",
            fields_fn=lambda r: (r["code"],),
            extra_fn=lambda r: str(r.get("module_path") or ""),
        )
    return items[:24]


def _invoke_copilot_cli(payload: dict[str, Any]) -> dict[str, Any]:
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": "请先在智能体中心完成模型配置"},
        )
    node = shutil.which("node")
    cli = paths.AGENT_CODE_DIR / "growth-agent" / "src" / "asset-copilot-cli.js"
    if not node or not cli.exists():
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": "资产维护智能体运行入口不可用"},
        )
    try:
        ai_prompt_store.ensure_all()
        with ai_concurrency.sync_agent_slot():
            proc = subprocess.run(
                [node, str(cli)],
                cwd=paths.AGENT_CODE_DIR,
                env=ai_config_service.agent_env(),
                input=json.dumps(payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                timeout=90,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": "模型响应超时（90 秒），请稍后重试"},
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": "无法启动资产维护智能体进程"},
        ) from exc

    try:
        result = json.loads(proc.stdout.strip())
    except json.JSONDecodeError as exc:
        detail = (proc.stderr or proc.stdout or "无输出").strip()[:260]
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": f"模型返回格式异常：{detail}"},
        ) from exc

    if proc.returncode != 0 or not result.get("ok"):
        raw_err = str(result.get("error") or "模型调用失败")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": classify_node_model_error(raw_err)},
        )
    return result


def run_chat(
    session: Session,
    actor: Actor,
    *,
    message: str,
    history: list[dict[str, str]] | None = None,
    section: str = "",
    active_label: str = "",
) -> dict[str, Any]:
    require_asset_copilot_actor(actor)
    text = message.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_MESSAGE", "message": "请输入要咨询或治理的内容"},
        )

    summary, lists = _gather_inventory(session, actor)
    context_items = _collect_context_items(session, actor, text, lists)
    result = _invoke_copilot_cli(
        {
            "message": text,
            "history": (history or [])[-6:],
            "section": section,
            "active_label": active_label,
            "summary": summary,
            "context_items": context_items,
        }
    )

    raw_data = result.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    by_code = {item["code"]: item for item in context_items}
    verified_refs: list[dict[str, str]] = []
    seen: set[str] = set()
    raw_refs = data.get("references")
    for raw_ref in raw_refs if isinstance(raw_refs, list) else []:
        if not isinstance(raw_ref, dict):
            continue
        code = str(raw_ref.get("code") or "").strip()
        if code and code in by_code and code not in seen:
            seen.add(code)
            real = by_code[code]
            verified_refs.append(
                {
                    "type": real["type"],
                    "id": real["id"],
                    "code": real["code"],
                    "name": real["name"],
                }
            )

    return {
        "ok": True,
        "model": str(result.get("model") or ""),
        "reply": str(data.get("reply") or ""),
        "references": verified_refs,
        "draft_seed": str(data.get("draft_seed") or "").strip() or None,
        "summary": summary,
    }
