"""Generic splitter for coarse candidates. No database access.

This is a first-pass splitter: it handles explicit enumerations and process arrows.
Children keep the parent evidence and are marked as suggested splits for later review.
"""

from __future__ import annotations

import re
from typing import Any

from app.extract.models import Candidate

_VERB = re.compile(
    r"支持|可以|可|能够|提供|包含|管理|配置|设置|查看|查询|提交|填写|展示|显示|生成|"
    r"绑定|修改|维护|选择|操作|处理|审批|发送|接收|计算|导入|导出|取消|确认|评价|分享|"
    r"购买|支付|退款|登录|注册|冻结|解冻|启用|禁用|重置|同步|对接|提醒|通知|分配|领取"
)
_ENUM_PREFIX = re.compile(
    r"^(?P<prefix>.*?(?:支持|可以|可|能够|提供|包含|管理|配置|设置|查看|查询|提交|"
    r"填写|展示|显示|生成|绑定|修改|维护|选择|操作|处理|审批|发送|接收|计算|导入|导出))"
    r"(?P<items>.+)$"
)
_SEPARATORS = re.compile(r"、|以及|和")
_ARROW = re.compile(r"→|->|=>|—>|然后|之后|最后")
_RULE_SPLIT = re.compile(r"[；;]")


def _clean_parens(text: str) -> str:
    return re.sub(r"[（(][^）)]*[）)]", "", text)


def _unique(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        key = item.strip(" ，,；;、")
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(key)
    return result


def _split_enumeration(text: str) -> list[str]:
    candidate_text = _clean_parens(text)
    match = _ENUM_PREFIX.match(candidate_text)
    if not match:
        return []
    prefix = match.group("prefix").strip()
    items_text = match.group("items").strip(" 。；;")
    if not prefix or "：" in items_text or ":" in items_text:
        return []
    items = [item.strip(" ，,。；;和以及") for item in _SEPARATORS.split(items_text)]
    items = [item for item in items if len(item) >= 2 and not re.fullmatch(r"[\d.\-—/]+", item)]
    if len(items) < 2:
        return []
    children = []
    for item in items:
        if item.startswith(("并", "且")):
            item = item[1:].strip()
        child = f"{prefix}{item}"
        if len(child) >= 4 and _VERB.search(child):
            children.append(child)
    return _unique(children) if len(children) >= 2 else []


def _split_atom(text: str) -> tuple[list[str], str]:
    enum_children = _split_enumeration(text)
    if enum_children:
        return enum_children, "enumeration"
    sentences = [part.strip(" ，,。；;") for part in re.split(r"[；;。]", text)]
    sentences = [part for part in sentences if len(part) >= 4 and _VERB.search(part)]
    if len(sentences) >= 2:
        return _unique(sentences), "sentence"
    return [text], "none"


def _split_process(text: str) -> tuple[list[str], str]:
    parts = [part.strip(" ，,。；;") for part in _ARROW.split(text)]
    parts = [part for part in parts if len(part) >= 2]
    if len(parts) >= 2:
        return _unique(parts), "workflow"
    sentences = [part.strip(" ，,。；;") for part in re.split(r"[；;。]", text)]
    sentences = [part for part in sentences if len(part) >= 3]
    if len(sentences) >= 2:
        return _unique(sentences), "workflow"
    return [text], "none"


def _split_rule(text: str) -> tuple[list[str], str]:
    sentences = [part.strip(" ，,。；;") for part in _RULE_SPLIT.split(text)]
    sentences = [part for part in sentences if len(part) >= 4]
    if len(sentences) >= 2:
        return _unique(sentences), "rule_split"
    return [text], "none"


def split_candidate(candidate: Candidate) -> list[dict[str, Any]]:
    if candidate.content_kind not in {"atom", "business_process", "business_rule"}:
        return []
    if candidate.content_kind == "atom":
        statements, mode = _split_atom(candidate.statement)
        child_kind = "atom"
    elif candidate.content_kind == "business_process":
        statements, mode = _split_process(candidate.statement)
        child_kind = "process_step"
    else:
        statements, mode = _split_rule(candidate.statement)
        child_kind = "business_rule"

    children = []
    for index, statement in enumerate(statements, start=1):
        children.append(
            {
                "parent_id": candidate.candidate_id,
                "child_id": f"{candidate.candidate_id}-{index:02d}",
                "parent_kind": candidate.content_kind,
                "child_kind": child_kind,
                "parent_statement": candidate.statement,
                "child_statement": statement,
                "split_mode": mode,
                "step_order": index if child_kind == "process_step" else "",
                "module_path": candidate.module_path,
                "business_domain": candidate.business_domain,
                "terminals": candidate.terminals,
                "roles": candidate.roles,
                "rule_type": candidate.rule_type,
                "scope": candidate.scope,
                "parameter_clues": candidate.parameter_clues,
                "source_file": candidate.source_file,
                "locator_type": candidate.locator_type,
                "locator_text": candidate.locator_text,
                "locator": candidate.locator,
                "raw_text": candidate.raw_text,
                "confidence": round(
                    max(0.2, candidate.confidence - (0.05 if mode != "none" else 0)), 3
                ),
                "needs_review": candidate.needs_review or mode != "none",
            }
        )
    return children


SPLIT_HEADERS = [
    "父ID",
    "子ID",
    "父类型",
    "子类型",
    "父内容",
    "子内容",
    "拆分方式",
    "步骤序号",
    "模块路径",
    "业务域",
    "终端",
    "角色",
    "规则类型",
    "适用范围",
    "参数线索",
    "来源文件",
    "定位",
    "原文",
    "置信度",
    "复核状态",
]

KIND_DISPLAY = {
    "atom": "原子需求",
    "business_process": "业务流程",
    "business_rule": "业务规则",
    "process_step": "流程步骤",
}


def split_row(child: dict[str, Any]) -> dict[str, Any]:
    return {
        "父ID": child["parent_id"],
        "子ID": child["child_id"],
        "父类型": KIND_DISPLAY.get(child["parent_kind"], child["parent_kind"]),
        "子类型": KIND_DISPLAY.get(child["child_kind"], child["child_kind"]),
        "父内容": child["parent_statement"],
        "子内容": child["child_statement"],
        "拆分方式": child["split_mode"],
        "步骤序号": child["step_order"],
        "模块路径": child["module_path"],
        "业务域": child["business_domain"],
        "终端": "、".join(child["terminals"]),
        "角色": "、".join(child["roles"]),
        "规则类型": child["rule_type"],
        "适用范围": child["scope"],
        "参数线索": child["parameter_clues"],
        "来源文件": child["source_file"],
        "定位": child["locator_text"],
        "原文": child["raw_text"],
        "置信度": child["confidence"],
        "复核状态": "待复核" if child["needs_review"] else "通过",
    }
