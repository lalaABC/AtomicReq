"""按阅读对象把可复核的项目事实装配进文档正文。客户版精炼专业全中文，内部版保留完整追踪。"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from app.services.ai_document_diagrams import build_page_inventory, collect_flowcharts
from app.services.ai_requirement_document_source import TRACE_HEADERS
from app.services.common import HOURS_PER_DAY, estimate_total, hours_to_days, round_hours
from app.services.project_document.constants import ESTIMATE_ROLES, ROLE_LABELS

type Data = dict[str, Any]

_BOILERPLATE_PENDING = {
    "异常时如何处理",
    "核对纳入项的工时明细与总数",
    "未挂载业务流程",
}


def _paragraph(text: str) -> Data:
    return {"type": "paragraph", "text": text}


def _heading(text: str) -> Data:
    return {"type": "heading", "level": 2, "text": text}


def _table(headers: list[str], rows: list[list[str]]) -> Data:
    return {"type": "table", "headers": headers, "rows": rows}


def _append_global_flowcharts(blocks: dict[str, list[Data]], diagrams: list[Data]) -> None:
    if not diagrams:
        return
    blocks["overview"].append(_heading("核心业务流程图"))
    for diagram in diagrams:
        blocks["overview"].append({"type": "heading", "level": 3, "text": diagram["title"]})
        blocks["overview"].append(diagram)


def _scope_details(f: Data) -> list[str]:
    lines = []
    fields = ("subgroup", "page")
    path = " › ".join(dict.fromkeys(f[k] for k in fields if f.get(k) and f[k] != "默认分组"))
    if path:
        lines.append("业务位置　" + path)
    if f.get("full_name") and f["name"] != f["full_name"]:
        lines.append("完整名称　" + f["full_name"])
    if f.get("exclusions"):
        lines.append("本项不含　" + "、".join(f["exclusions"]))
    source = [f.get(k) for k in ("source", "source_code", "asset_code", "asset_version")]
    if any(source):
        lines.append("来源　" + " · ".join(str(v) for v in source if v))
    if f.get("custom_difference") and f.get("standard_statement"):
        lines.append("标准能力　" + f["standard_statement"])
    if f.get("permissions"):
        lines.append("内部权限　" + "、".join(f["permissions"]))
    if f.get("dependencies"):
        lines.append("依赖　" + "、".join(f["dependencies"]))
    return lines


def _scope_blocks(
    blocks: list[Data],
    features: dict[str, Data],
    pending: dict[str, list[str]],
    internal: bool,
    domain_diagrams: dict[str, list[Data]],
) -> list[Data]:
    output = []
    index = 0
    for block in blocks:
        if block["type"] != "table":
            output.append(block)
            continue
        index += 1
        group = features[block["rows"][0][0]]["group"]
        output.extend([_heading(f"4.{index} {group}"), block])
        for item_idx, row in enumerate(block["rows"], 1):
            feature = features[row[0]]
            if internal:
                refs = [*feature["acceptance_ids"], *pending[row[0]]]
                missing = [ref for ref in refs if not any(ref in text for text in row)]
                if missing:
                    row[4] += "　" + "、".join(missing)
                details = _scope_details(feature)
                if details:
                    output.append(_paragraph(row[0] + "　" + " ｜ ".join(details)))
            else:
                # 客户交付版用国内标准中文需求编号，去掉研发编码尾巴与机器属性拼接行。
                row[0] = f"需求 {index}.{item_idx}"
        for diagram in domain_diagrams.get(group, ()):
            title = f"业务流程图：{diagram['title']}"
            output.extend([{"type": "heading", "level": 3, "text": title}, diagram])
    return output


def _acceptance_line(case: Data, feature: Data) -> str:
    ids = "、".join(filter(None, [case["feature"], case["quality"]]))
    result = case["result"] or f"通过条件待确认（{feature['pending_id']}）"
    if not case.get("text_only"):
        detail = [
            f"{label}　{case[key]}"
            for key, label in (("scenario", "场景"), ("given", "前提"), ("when", "操作"))
            if case.get(key)
        ]
        result = " ｜ ".join([*detail, "预期　" + result])
    return f"{case['code']}　{ids}　{result}"


def _customer_pending_rows(pending: list[list[str]], features: dict[str, Data]) -> list[list[str]]:
    """客户版只展示真正需要业务拍板的具体事项，过滤纯内部/笼统占位条目并改为中文编号。"""
    rows: list[list[str]] = []
    for _, target, detail in pending:
        if target == "工时汇总":
            continue
        parts = [p.strip() for p in detail.split("、") if p.strip() not in _BOILERPLATE_PENDING]
        if not parts:
            continue
        subject = features[target]["name"] if target in features else target
        rows.append([f"待确认 {len(rows) + 1:02d}", subject, "、".join(parts)])
    return rows


def _append_hours(blocks: dict[str, list[Data]], payload: Data) -> None:
    """按快照计算，工时不交给模型推断或重写。对外 PRD 不展示工作量，内部评审版保留明细。"""
    if payload["audience"] != "internal":
        return
    facts = payload["hours"]
    total = facts["total"]
    verified = facts["hours_verified"]
    rows = []
    subtotals = []
    for feature in payload["requirements"]:
        estimate = feature["estimate"]
        subtotal = estimate_total(estimate)
        subtotals.append(subtotal)
        complete = set(estimate) == set(ESTIMATE_ROLES) and min(estimate.values()) >= 0
        if verified and not complete:
            raise ValueError("工时明细缺少岗位或存在负值，请先核对")
        rows.append(
            [
                feature["code"],
                *(f"{estimate[k]:.2f}" if k in estimate else "—" for k in ESTIMATE_ROLES),
                f"{subtotal:.2f}" if complete else "待核",
            ]
        )
    if verified and round_hours(sum(subtotals)) != total:
        raise ValueError("工时汇总与纳入功能不一致，请重新核对")
    headers = ["功能", *(ROLE_LABELS[k] for k in ESTIMATE_ROLES), "小计"]
    blocks["scope"].extend([_heading("五岗位工时明细（小时）"), _table(headers, rows)])
    formula = (
        "总工时 T = Σ hᵢ，hᵢ 是第 i 项纳入功能的各岗位小时合计。"
        f"人天 D = T ÷ {HOURS_PER_DAY}，每人天 {HOURS_PER_DAY} 小时，四舍五入至两位。"
        "排除项不计，明细不全或不符时不折算。"
    )
    if verified:
        sample = f"本版复算　{total:.2f} ÷ {HOURS_PER_DAY} ≈ {hours_to_days(total):.2f} 人天。"
        summary = f"{total:.2f} 小时，折合 {hours_to_days(total):.2f} 人天"
    else:
        sample = f"仅作换算示例　{HOURS_PER_DAY} 小时折合 1.00 人天。"
        summary = f"待核对（{facts['pending']}）"
    blocks["scope"].extend([_heading("本期功能工时核算"), _paragraph(formula + sample)])
    blocks["appendix"].append(_paragraph("工时汇总　" + summary))


def _prepend_revision_table(blocks: dict[str, list[Data]], payload: Data, phase: str) -> None:
    """在文档开篇插入标准 PRD 版本修订记录表，替代副标题里的标签拼接。"""
    version = str(payload["project"].get("version") or f"R{payload['project']['revision']}")
    date_text = str(payload["project"].get("updated_date") or datetime.now().strftime("%Y-%m-%d"))
    stage = "初稿" if phase == "draft" else "正式版"
    edition = "内部评审版" if payload["audience"] == "internal" else "对外方案版"
    has_proto = bool((payload.get("prototype") or {}).get("pages"))
    note = (
        "依据本期确认需求与原型走查材料定稿发布"
        if phase == "final"
        else ("依据本期需求清单与原型材料生成初稿" if has_proto else "依据本期需求清单生成初稿")
    )
    revision_table = _table(
        ["版本", "日期", "阶段", "文档类型", "修订说明"],
        [[version, date_text, stage, edition, note]],
    )
    blocks["intro"][:0] = [_heading("版本修订记录"), revision_table]


def _add_internal_sections(
    blocks: dict[str, list[Data]],
    payload: Data,
    features: dict[str, Data],
    pending: list[list[str]],
) -> None:
    general = [row[0] for row in pending if row[1] not in features and row[1] != "工时汇总"]
    if general:
        blocks["overview"].append(_paragraph("待核对　" + "、".join(general)))
    blocks["acceptance"].append(
        {
            "type": "bullets",
            "items": [_acceptance_line(c, features[c["feature"]]) for c in payload["acceptance"]],
        }
    )
    matrix = [[code, "、".join(f["acceptance_ids"])] for code, f in features.items()]
    for quality in payload["nonFunctional"]:
        feature = features[quality["feature"]]
        goal = quality["result"] or f"待确认（{feature['pending_id']}）"
        blocks["quality"].append(
            _paragraph(
                f"{quality['code']}　{quality['name']}　"
                f"{quality['feature']} · {quality['acceptance']}　{goal}"
            )
        )
        matrix.append([quality["code"], quality["acceptance"]])
    if pending:
        blocks["tracking"].append(_table(["编号", "关联项", "待确认事项"], pending))
    if payload["questions"]:
        blocks["tracking"].append(_table(["原问题", "已记录答复"], payload["questions"]))
    if payload.get("excluded"):
        blocks["excluded"].append(
            _paragraph("本期不做　" + "、".join(item["name"] for item in payload["excluded"]))
        )
    blocks["appendix"].extend([_heading("追踪矩阵"), _table(TRACE_HEADERS, matrix)])


def _add_customer_sections(
    blocks: dict[str, list[Data]],
    payload: Data,
    features: dict[str, Data],
    pending: list[list[str]],
) -> None:
    acceptance_rows = [
        [
            f"验收 {idx:02d}",
            features[c["feature"]]["name"],
            c["result"] or "通过条件待业务确认",
        ]
        for idx, c in enumerate(payload["acceptance"], 1)
    ]
    blocks["acceptance"].append(_table(["序号", "对应功能", "业务验收标准"], acceptance_rows))
    for quality in payload["nonFunctional"]:
        feature = features[quality["feature"]]
        goal = quality["result"] or "具体指标待业务确认"
        blocks["quality"].append(_paragraph(f"{quality['name']}要求 · {feature['name']}：{goal}"))
    customer_pending = _customer_pending_rows(pending, features)
    if customer_pending:
        blocks["tracking"].append(_table(["编号", "涉及功能", "待确认业务事项"], customer_pending))
    missing_excluded = [
        item["name"]
        for item in payload.get("excluded") or []
        if not any(item["name"] in str(b) for b in blocks["excluded"])
    ]
    if missing_excluded:
        blocks["excluded"].append(
            _paragraph("本期暂不纳入项：" + "、".join(missing_excluded) + "。")
        )


def add_references(data: Data, payload: Data, phase: str) -> None:
    blocks = {s["id"]: s["blocks"] for s in data["sections"]}
    features = {f["code"]: f for f in payload["requirements"]}
    internal = payload["audience"] == "internal"
    pending = [list(row) for row in payload["pending"]]
    for conflict in data["conflicts"]:
        code = f"TBD-{len(pending) + 1:02d}"
        conflict["code"] = code
        pending.append([code, conflict["feature"], conflict["question"]])
    refs = defaultdict(list)
    for code, target, _ in pending:
        refs[target].append(code)
    _prepend_revision_table(blocks, payload, phase)
    global_diagrams, domain_diagrams = collect_flowcharts(payload, features)
    _append_global_flowcharts(blocks, global_diagrams)
    blocks["scope"][:] = _scope_blocks(blocks["scope"], features, refs, internal, domain_diagrams)
    page_rows = build_page_inventory(payload)
    if page_rows:
        page_headers = ["序号", "所属端", "所属模块", "页面名称", "关联功能 / 说明"]
        blocks["scope"][:0] = [_heading("页面清单"), _table(page_headers, page_rows)]
    if internal:
        _add_internal_sections(blocks, payload, features, pending)
    else:
        _add_customer_sections(blocks, payload, features, pending)
    _append_hours(blocks, payload)
