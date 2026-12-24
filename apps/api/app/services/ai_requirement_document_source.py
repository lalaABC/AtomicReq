"""按阅读对象整理需求文档的写作依据，统一编号与版本摘要。"""

from __future__ import annotations

import re
from typing import Any

from app.services.ai_document_prototype import (
    has_generation_in_progress as has_generation_in_progress,
)
from app.services.ai_document_prototype import (
    latest_ready_prototype as latest_ready_prototype,
)
from app.services.ai_document_sensitive import (
    SENSITIVE_RULES as SENSITIVE_RULES,
)
from app.services.ai_document_sensitive import (
    _redact as _redact,
)
from app.services.ai_document_sensitive import (
    sensitive_kind as sensitive_kind,
)
from app.services.ai_requirement_document_memory import memory_terms
from app.services.common import canonical_hash, hours_to_days
from app.services.customer_scope import _confirmed, public_text
from app.services.project_document.constants import ExportAudience
from app.services.project_document.specification import (
    Feature,
    estimate_complete,
    index_specification,
)
from app.services.project_flow_service import normalize_steps


def _customer_fact(value: Any, private: tuple[str, ...] = ()) -> str:
    text = public_text(value, private)
    return "" if not text or sensitive_kind(text) else text


def _customer_list(values: list[Any], private: tuple[str, ...] = ()) -> list[str]:
    return list(dict.fromkeys(text for value in values if (text := _customer_fact(value, private))))


SECTION_OUTLINE = (
    ("intro", "1 引言"),
    ("overview", "2 总体描述"),
    ("roles", "3 角色与对象"),
    ("scope", "4 功能需求"),
    ("quality", "5 非功能需求"),
    ("interfaces", "6 数据与接口"),
    ("acceptance", "7 验收标准"),
    ("tracking", "8 需求追踪"),
    ("excluded", "9 分期实施"),
    ("appendix", "附录"),
)
SCOPE_HEADERS = ["编号", "名称", "需求描述", "业务规则", "异常与验收"]
ACCEPTANCE_HEADERS = ["用例编号", "对应需求", "业务结果"]
TRACE_HEADERS = ["需求编号", "验收用例"]
type Row = dict[str, Any]


def _process(process: Row, internal: bool) -> Row:
    node_numbers = {step["key"]: step["seq"] for step in process["steps"] if step["key"]}

    def branch(value: str) -> str:
        if internal:
            return value
        targets = re.split(r"[,，;；|]+", value)
        return "、".join(
            f"第{node_numbers[t]}步" for v in targets if (t := v.strip()) in node_numbers
        )

    steps = [
        {
            **{k: step[k] for k in ("seq", "role", "terminal", "condition", "inputs", "outputs")},
            "type": step["type_label"],
            "next": branch(step["next_step_key"]),
            "reject": branch(step["reject_branch"]),
            **({"key": step["key"]} if internal else {}),
        }
        for step in process["steps"]
    ]
    return {
        "name": process["name"],
        "description": process["description"],
        "sla": process["sla_policy"],
        "steps": steps,
    }


def _confirmed_flows(
    ctx: Row, features: list[Feature], private: tuple[str, ...], internal: bool
) -> list[Row]:
    """已确认项目流程只投影业务节点，关联到文档编号。剔除只服务于已排除项的流程。"""
    mapping = {f.item["code"]: f.code for f in features}
    results = []
    for flow in ctx.get("flows") or []:
        if flow.get("status") != "confirmed" or (not internal and not _confirmed(flow)):
            continue
        codes = flow.get("related_requirement_codes") or []
        refs = sorted({mapping[code] for code in codes if code in mapping})
        if codes and not refs:
            continue
        title = public_text(flow.get("title"), private)
        steps = [
            {
                k: (public_text(v.rstrip("？?"), private) if isinstance(v, str) else v)
                for k, v in step.items()
            }
            for step in normalize_steps(flow.get("steps"))
        ]
        # 缺失节点时不能拼接首尾形成并不存在的业务路径。
        if title and len(steps) >= 2 and all(s.get("label") for s in steps):
            results.append({"title": title, "steps": steps, "features": refs})
    return results


def _feature_payload(feature: Feature, internal: bool) -> Row:
    item = feature.item
    standard = item["statement"] if item["origin"] != "greenfield" else ""
    scope = item["description"] or item["statement"]
    group, subgroup = item["level1"], item["level2"]
    if not internal:
        scope = _customer_fact(scope, item["private_values"])
        standard = _customer_fact(standard, item["private_values"])
    return {
        "code": feature.code,
        "name": feature.title,
        "full_name": item["name"] if internal else "",
        "group": group
        if internal
        else _customer_fact(group, item["private_values"])
        or f"业务域 {feature.code.split('-')[1]}",
        "subgroup": subgroup if internal else _customer_fact(subgroup, item["private_values"]),
        "scope": scope,
        "is_standard": bool(item.get("is_standard")),
        "standard_statement": standard if internal or standard == scope else "",
        "custom_difference": scope if standard and scope != standard else "",
        "roles": item["roles"]
        if internal
        else _customer_list(item["roles"], item["private_values"]),
        "terminals": item["terminals"]
        if internal
        else _customer_list(item["terminals"], item["private_values"]),
        "page": item["page_name"]
        if internal
        else _customer_fact(item["page_name"], item["private_values"]),
        "inputs": item["io"]["inputs"]
        if internal
        else _customer_list(item["io"]["inputs"], item["private_values"]),
        "outputs": item["io"]["outputs"]
        if internal
        else _customer_list(item["io"]["outputs"], item["private_values"]),
        "scenarios": item["io"]["scenario"]
        if internal
        else _customer_list(item["io"]["scenario"], item["private_values"]),
        "preconditions": item["io"]["preconditions"] if internal else [],
        "fields": item["fields"] if internal else item["business_fields"],
        "rules": [
            "：".join(v for v in (rule["name"], rule["statement"]) if v) for rule in item["rules"]
        ],
        "confirmed_constraints": item["constraints"],
        "exclusions": item["exclusions"]
        if internal
        else _customer_list(item["exclusions"], item["private_values"]),
        "processes": [_process(process, internal) for process in item["processes"]],
        "acceptance_ids": [criterion.code for criterion in feature.criteria],
        "pending_id": feature.pending,
        "hours": item["hours"] if internal else None,
        "estimate": item["estimate"] if internal else {},
        "source": item["origin_label"] if internal else "",
        **(
            {
                "source_code": item["code"],
                "layer": item.get("layer", ""),
                "variant_config": {
                    k: v
                    for k, v in item.get("variant_config", {}).items()
                    if k in ("fields", "columns", "rules", "constraints")
                    and isinstance(v, list)
                    and all(isinstance(value, str) for value in v)
                }
                if isinstance(item.get("variant_config"), dict)
                else {},
                "asset_code": item["atom_code"],
                "asset_version": item["semver"],
                "permissions": item["permissions"],
                "dependencies": item["dependencies"],
                "test_cases": item.get("test_cases", []),
            }
            if internal
            else {}
        ),
    }


def _excluded(ctx: Row, internal: bool) -> list[Row]:
    rows = []
    for item in sorted(ctx["excluded"], key=lambda i: (i["code"], i["id"])):
        name = item["name"]
        scope = item["description"] or item["statement"]
        if not internal:
            name = _customer_fact(item["customer_name"] or name, item["private_values"])
            scope = _customer_fact(scope, item["private_values"])
        rows.append({"name": name or "未命名功能", "scope": scope})
    return rows


def _prototype_payload(
    snapshot: Row | None, internal: bool, private: tuple[str, ...], pending: str
) -> Row:
    if not snapshot:
        return {}
    pages = []
    for page in snapshot["pages"]:
        title = page["title"]
        module = page.get("module", "")
        text = page.get("visible_text", "")
        if not internal:
            title = public_text(title, private)
            module = public_text(module, private)
            text = "\n".join(v for v in text.splitlines() if public_text(v, private))
        pages.append(
            {
                "title": title,
                "module": module,
                "channel": page.get("channel", ""),
                "nav_hidden": bool(page.get("nav_hidden")),
                "visible_text": text if internal else text[:1800],
                **({"page_id": page.get("page_id")} if internal else {}),
            }
        )
    return {
        "pages": pages,
        "open_count": snapshot.get("open_count", 0),
        "pending_id": pending,
        "usage": "页面及批注用于走查。批注即使已处理，也须以确认的项目需求为准。",
        **(
            {
                "annotations": [
                    {
                        "page_id": a["page_id"],
                        "status": a["status"],
                        "note": a["note"],
                    }
                    for a in snapshot.get("annotations", [])
                ]
            }
            if internal
            else {}
        ),
    }


def _answers(ctx: Row, private: tuple[str, ...]) -> list[list[str]]:
    """对客只发送明确标注可公开的已确认问答，普通答复保留在内部评审版。"""
    answers = []
    for row in ctx["questions"]:
        if row.get("visibility") not in ("public", "external", "customer") or not _confirmed(row):
            continue
        question = public_text(str(row.get("question") or "").rstrip("？?"), private)
        answer = public_text(row.get("answer"), private)
        if question and answer:
            answers.append([question, answer])
    return answers


def _customer_project_name(project: Row, private: tuple[str, ...]) -> str:
    """无客户隐私词时保留正式项目名；命中客户名称或敏感词则退回「本项目」。"""
    name = str(project.get("customer_name") or "").strip()
    corp = re.sub(r"(?:有限责任|股份有限|有限)?公司$", "", name)
    brand = re.sub(r"(?:科技|信息|软件|网络|集团|电子|数科|数据)+$", "", corp)
    extras = [v for v in (name, corp, brand) if len(v) >= 2]
    return _customer_fact(project.get("name"), (*private, *extras)) or "本项目"


def build_document_payload(
    ctx: Row,
    prototype: Row | None,
    audience: ExportAudience,
    *,
    repair_feedback: list[str] | None = None,
) -> Row:
    """从同一份内部快照生成分受众的独立输入，校验修订不会改变来源版本。"""
    if audience not in ("customer", "internal"):
        raise ValueError("未知的需求文档阅读对象")
    internal = audience == "internal"
    spec = index_specification({**ctx, "audience": audience})
    project = ctx["project"]
    private = tuple({value for item in ctx["items"] for value in item["private_values"]})
    prototype_pending = ""
    if prototype and prototype.get("open_count"):
        prototype_pending = spec.add_pending("原型走查", "核对尚未处理的走查意见与本期范围")
    acceptance = [
        {
            "code": ac.code,
            "feature": feature.code,
            "quality": ac.quality_code,
            "scenario": ac.source.get("scenario", "") if internal or ac.source.get("then") else "",
            "given": ac.source.get("given", "") if internal else "",
            "when": ac.source.get("when", "") if internal else "",
            "result": ac.source.get("then", ""),
            "category": ac.source.get("category", ""),
            "text_only": ac.source.get("text_only", ""),
        }
        for feature in spec.features
        for ac in feature.criteria
    ]
    nfr = [
        {
            "code": ac.quality_code,
            "name": ac.quality_name,
            "feature": feature.code,
            "acceptance": ac.code,
            "result": ac.source.get("then", ""),
        }
        for feature in spec.features
        for ac in feature.criteria
        if ac.quality_code
    ]
    payload: Row = {
        "audience": audience,
        "project": {
            "name": (project["name"] if internal else _customer_project_name(project, private)),
            "code": project["code"] if internal else "",
            "customer_name": (
                public_text(project.get("customer_name") or "", private) if internal else ""
            ),
            "industry": (project.get("industry") or "")
            if internal
            else _customer_fact(project.get("industry")),
            "region": (project.get("region") or "") if internal else "",
            "revision": project["revision"],
            "version": project.get("baseline_version") or f"R{project['revision']}",
            "status": ctx["status_label"],
            "endpoints": project["endpoints"]
            if internal
            else _customer_list(project["endpoints"], private),
            "tech_stack": project["tech_stack"] if internal else [],
        },
        "sectionOutline": [{"id": key, "title": title} for key, title in SECTION_OUTLINE],
        "ids": {
            "fr": [feature.code for feature in spec.features],
            "nfr": [row["code"] for row in nfr],
            "ac": [row["code"] for row in acceptance],
            "tbd": [row[0] for row in spec.pending],
        },
        "requirements": [_feature_payload(feature, internal) for feature in spec.features],
        "nonFunctional": nfr,
        "acceptance": acceptance,
        "excluded": _excluded(ctx, internal),
        "flows": _confirmed_flows(ctx, spec.features, private, internal),
        "pending": spec.pending,
        "questions": spec.answers if internal else _answers(ctx, private),
        "memories": memory_terms(ctx, internal, private),
        "prototype": _prototype_payload(prototype, internal, private, prototype_pending),
        "hours": {
            "hours_verified": spec.hours_verified,
            "total": ctx["total_hours"],
            "days": hours_to_days(ctx["total_hours"]) if spec.hours_verified else None,
            "pending": spec.hours_pending,
            "estimate_complete": all(estimate_complete(f.item) for f in spec.features),
            "formula": "T = 各纳入功能五岗位小时之和，D = T ÷ 8，四舍五入保留两位",
        },
        "sectionSchema": {
            "scope_headers": SCOPE_HEADERS,
            "acceptance_headers": ACCEPTANCE_HEADERS,
            "trace_headers": TRACE_HEADERS,
        },
    }
    payload = _redact(payload)
    payload["sourceHash"] = canonical_hash(
        {
            "payload": payload,
            "prototype": (prototype or {}).get("fingerprint"),
            "approval": project.get("approved_hash"),
            "identity": [project["id"], [(f.item["id"], f.item["code"]) for f in spec.features]],
            "evidence": ctx.get("confirmation_evidence"),
            "variants": [canonical_hash(f.item.get("variant_config") or {}) for f in spec.features],
        }
    )
    if repair_feedback:
        payload["repairFeedback"] = _redact(repair_feedback)
    return payload
