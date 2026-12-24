"""按项目范围编排需求、验收、非功能约束与待确认事项，编号只在本版内使用。"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.services.common import round_hours
from app.services.customer_scope import public_text
from app.services.project_document.constants import ESTIMATE_ROLES
from app.services.project_document.fields import _text

STRENGTH = {"P0": "必须", "P1": "建议", "P2": "可选"}
QUALITY = {
    "performance": ("PER", "性能"),
    "reliability": ("REL", "可靠性"),
    "security": ("SEC", "安全性"),
    "usability": ("USE", "易用性"),
    "compatibility": ("COM", "兼容性"),
    "maintainability": ("MNT", "可维护性"),
    "nfr": ("GEN", "其他质量要求"),
}
_UNDECIDED = re.compile(
    r"待(?:人工|内部|客户|双方|进一步|最终|业务)?(?:答复|明确|确认|补充|定|评审|核定)|"
    r"尚待|有待|待定|暂定|尚未确认|未确认|[?？]|\b(?:TODO|TBD|pending)\b",
    re.I,
)


@dataclass
class Criterion:
    code: str
    source: dict[str, str]
    quality_code: str = ""
    quality_name: str = ""


@dataclass
class Feature:
    code: str
    item: dict[str, Any]
    criteria: list[Criterion]
    pending: str = ""
    failure_unknown: bool = False
    open_questions: list[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        name = " ".join(self.item["name"].split())
        if self.item["semver"]:
            name = name.removesuffix(" · " + self.item["semver"]).strip()
        if not name:
            return "名称未定"
        return name if len(name) <= 24 else name[:23].rstrip() + "…"

    @property
    def strength(self) -> str:
        return STRENGTH.get(self.item["priority"], self.pending)

    @property
    def acceptance_ids(self) -> str:
        return "、".join(c.code for c in self.criteria)


@dataclass
class Specification:
    groups: dict[str, list[Feature]] = field(default_factory=dict)
    pending: list[list[str]] = field(default_factory=list)
    answers: list[list[str]] = field(default_factory=list)
    hours_pending: str = ""

    @property
    def hours_verified(self) -> bool:
        return bool(self.groups) and not self.hours_pending

    @property
    def features(self) -> list[Feature]:
        return [feature for group in self.groups.values() for feature in group]

    def add_pending(self, target: str, message: str) -> str:
        code = f"TBD-{len(self.pending) + 1:02d}"
        self.pending.append([code, target, message])
        return code


def estimate_complete(item: dict[str, Any]) -> bool:
    return (
        set(item["estimate"]) == set(ESTIMATE_ROLES)
        and all(v >= 0 for v in item["estimate"].values())
        and (item["origin"] != "greenfield" or item["hours"] > 0)
    )


def _scope_missing(feature: Feature) -> list[str]:
    item = feature.item
    missing = []
    if not (item["description"] or item["statement"]):
        missing.append("功能范围")
    if not str(item.get("name") or "").strip():
        missing.append("功能名称")
    if item["priority"] not in STRENGTH:
        missing.append("需求强度")
    return missing


def _acceptance_missing(feature: Feature, internal: bool) -> list[str]:
    item = feature.item
    missing = []
    if not item["acceptance"]:
        missing.append("未录入结构化验收标准" if internal else "通过条件")
    elif any(not entry["then"] for entry in item["acceptance"]):
        missing.append("可观察的通过条件")
    return missing


def _missing(feature: Feature, internal: bool) -> list[str]:
    item = feature.item
    missing = _scope_missing(feature) + _acceptance_missing(feature, internal)
    if not item["rules"] and not item["constraints"] and not internal:
        missing.append("适用规则")
    if not internal and not item["roles"]:
        missing.append("业务办理角色")
    if feature.failure_unknown:
        missing.append("异常时如何处理")
    if internal:
        missing.extend(item["gaps"])
        if not estimate_complete(item):
            missing.append("工时待估")
    return list(dict.fromkeys(missing))


def _customer_item(item: dict[str, Any]) -> dict[str, Any]:
    """不把内部待确认原话或测试步骤当成已确定的客户交付内容。"""

    def clean(value: str) -> str:
        return "" if _UNDECIDED.search(value) else public_text(value, item["private_values"])

    def visible(values: list[str]) -> list[str]:
        return [value for value in values if clean(value)]

    processes = []
    for process in item["processes"]:
        if not process["visible"] or not clean(process["name"]):
            continue
        steps = [
            {
                **step,
                **{
                    k: clean(step[k])
                    for k in ("role", "terminal", "condition", "inputs", "outputs")
                },
            }
            for step in process["steps"]
        ]
        processes.append(
            {
                **process,
                "steps": steps,
                "description": clean(process["description"]),
                "sla_policy": clean(process["sla_policy"]),
            }
        )
    return {
        **item,
        "name": item["customer_name"] or clean(item["name"]) or "名称未定",
        "description": clean(item["description"]),
        "statement": clean(item["statement"]),
        "page_name": clean(item["page_name"]),
        "roles": visible(item["roles"]),
        "terminals": visible(item["terminals"]),
        "io": {key: visible(values) for key, values in item["io"].items()},
        "business_fields": visible(item["business_fields"]),
        "constraints": visible(item["business_rules"]),
        "exclusions": visible(item["exclusions"]),
        "processes": processes,
        "rules": [
            {
                "name": clean(rule["name"]),
                "statement": clean(rule["statement"]),
                "rule_type": rule["rule_type"],
            }
            for rule in item["rules"]
            if rule["visibility"] == "customer"
            and (clean(rule["statement"]) or (not rule["statement"] and clean(rule["name"])))
        ],
        "acceptance": [
            {
                "category": entry["category"],
                "text_only": entry.get("text_only", ""),
                "scenario": clean(entry["scenario"])
                if entry.get("visibility") != "internal"
                else "",
                "then": clean(entry["then"]) if entry.get("visibility") != "internal" else "",
            }
            for entry in item["acceptance"]
        ],
    }


def _acceptance_entry(entry: dict[str, str]) -> dict[str, str]:
    """装配和手工补录的整句验收会存入场景字段。保留原序号和原文，不覆盖结构化步骤。"""
    scenario = entry["scenario"]
    if scenario in {"验收场景", "随意", "待补充", "无", "暂无", "—"}:
        return {**entry, "scenario": ""}
    if not scenario or entry["then"] or entry["given"] or entry["when"]:
        return entry
    # 无结构的验收原句按约定引用。仅有操作或场景标题时仍需补充预期。
    if _UNDECIDED.search(scenario) or re.fullmatch(
        r".{0,12}(?:场景|流程|分支|用例|校验|测试|操作)", scenario.rstrip("。")
    ):
        return entry
    if not re.search(
        r"显示|展示|提示|可见|可用|可(?:以|直接|正常|获取|完整|查看|收到|下载|打开|保存|复制)|"
        r"能够|拒绝|成功|失败|不提交|无横向|不发生|不出现|无报错|无白屏|一致|自动|生成|"
        r"返回|变为|收到|验收通过|唤起|排序|排列|不允许|不可|不得|禁止|不支持|不超过|不少于",
        scenario,
    ):
        return entry
    return {**entry, "then": scenario, "text_only": "1"}


def _resolved_item(original: dict[str, Any], internal: bool) -> tuple[dict[str, Any], list[str]]:
    item = {**original, "acceptance": [_acceptance_entry(a) for a in original["acceptance"]]}
    if not internal:
        item = _customer_item(item)
    pending = []

    def unresolved(text: str) -> bool:
        if not _UNDECIDED.search(text):
            return False
        pending.append(text)
        return True

    if internal:
        item["constraints"] = [v for v in item["constraints"] if not unresolved(v)]
        item["rules"] = [r for r in item["rules"] if not unresolved(r["statement"] or r["name"])]
        for key in ("description", "statement"):
            if unresolved(item[key]):
                item[key] = ""
    item["acceptance"] = [
        {
            **a,
            "scenario": "" if unresolved(a["scenario"]) else a["scenario"],
            "then": "" if unresolved(a["then"]) else a["then"],
        }
        for a in item["acceptance"]
    ]
    return item, pending


def _questions(spec: Specification, questions: list[dict[str, Any]]) -> None:
    for row in questions:
        title = _text(row.get("question"))
        if not title:
            continue
        answer = _text(row.get("answer"))
        if answer:
            spec.answers.append([title, answer])
        else:
            spec.add_pending("必答" if row.get("required", True) else "选答", title)


def index_specification(ctx: dict[str, Any]) -> Specification:
    """两个受众共用同一编排顺序，缺少验收时留待补记录，不推断通过。"""
    spec = Specification()
    internal = ctx["audience"] == "internal"
    quality_counts: Counter[str] = Counter()
    ac_number = 0
    # 草稿和快照读取顺序不同。按模块、分组、原需求编码确定同一份内容的顺序。
    ordered = sorted(ctx["included"], key=lambda x: (x["level1"], x["level2"], x["code"], x["id"]))
    for original in ordered:
        item, pending = _resolved_item(original, internal)
        group = spec.groups.setdefault(item["level1"], [])
        code = f"FR-{len(spec.groups):02d}-{len(group) + 1:02d}"
        criteria = []
        for entry in item["acceptance"] or [{}]:
            ac_number += 1
            criterion = Criterion(f"AC-{ac_number:02d}", entry)
            category = str(entry.get("category") or "").lower()
            if category in QUALITY:
                key, criterion.quality_name = QUALITY[category]
                quality_counts[key] += 1
                criterion.quality_code = f"NFR-{key}-{quality_counts[key]:02d}"
            criteria.append(criterion)
        feature = Feature(code, item, criteria)
        feature.failure_unknown = not any(
            a["then"]
            and (
                a["category"] in {"negative", "exception"}
                or re.search(
                    r"拒绝|拦截|失败|异常|不允许|不可用|不提交|格式错误|缺少|为空|未加载|超出",
                    a["then"] + a["scenario"],
                )
            )
            for a in item["acceptance"]
        ) and not any(
            step["reject_branch"] for process in item["processes"] for step in process["steps"]
        )
        missing = _missing(feature, internal) + pending
        if any(rule.get("rule_type") == "calculation" for rule in item["rules"]):
            missing.append("核对计算公式、变量单位、适用条件、失效处理及可复算的验收数字")
        if missing:
            feature.open_questions = missing
            feature.pending = spec.add_pending(code, "、".join(missing))
        group.append(feature)
    if internal:
        _questions(spec, ctx["questions"])
    if spec.groups and (
        ctx["project"]["hours_unverified"]
        or not all(estimate_complete(f.item) for f in spec.features)
        or round_hours(sum(f.item["hours"] for f in spec.features)) != ctx["total_hours"]
    ):
        spec.hours_pending = spec.add_pending("工时汇总", "核对纳入项的工时明细与总数")
    return spec
