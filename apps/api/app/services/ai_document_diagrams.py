"""将已确认业务流程、挂载标准流程与原型/规划页面确定性转为 Mermaid 流程图与主页面清单。"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

type Data = dict[str, Any]

_MODAL_PAGE_RE = re.compile(
    r"(?:弹窗|弹层|弹出框|对话框|抽屉|浮层|提示框|确认框|气泡|遮罩|"
    r"modal|dialog|drawer|popup|popover|toast|sheet)",
    re.I,
)
_CHANNEL_LABELS = {
    "mobile": "小程序 / 移动端",
    "miniapp": "小程序",
    "app": "移动端 App",
    "h5": "移动端 H5",
    "admin": "PC 管理后台",
    "web": "PC 管理后台",
    "pc": "PC 管理后台",
    "screen": "数据大屏",
    "bigscreen": "数据大屏",
}


def _mermaid_label(text: str, default: str = "") -> str:
    clean = " ".join(str(text or "").splitlines()).replace('"', "'").strip()
    return clean or default


def build_flow_mermaid(flow: Data) -> Data | None:
    """将项目级已确认业务流程转为标准 Mermaid 流程图及中文摘要。"""
    steps = [s for s in (flow.get("steps") or []) if str(s.get("label") or "").strip()]
    if len(steps) < 2:
        return None
    lines, summary_parts = ["flowchart LR"], []
    for idx, step in enumerate(steps, 1):
        role = str(step.get("role") or "").strip()
        label = _mermaid_label(step.get("label") or "", "未命名节点")
        text = f"{role}：{label}" if role else label
        summary_parts.append(f"{idx}. {text}")
        if step.get("decisionLabel") or step.get("stepType") == "decision":
            decision = _mermaid_label(step.get("decisionLabel") or label, label)
            lines.append(f'    S{idx}{{"{decision}"}}')
        else:
            lines.append(f'    S{idx}["{text}"]')
    for idx, step in enumerate(steps, 1):
        if idx < len(steps):
            pass_label = _mermaid_label(step.get("passLabel") or "")
            lines.append(f"    S{idx} -->{f'|{pass_label}|' if pass_label else ''} S{idx + 1}")
        exc_action = _mermaid_label(step.get("exceptionAction") or "")
        if exc_action:
            exc_label = _mermaid_label(step.get("exceptionLabel") or "", "异常")
            lines.extend([f'    E{idx}["{exc_action}"]', f"    S{idx} -.->|{exc_label}| E{idx}"])
            target = step.get("exceptionLoopTargetIndex")
            if step.get("exceptionLoopBack") and isinstance(target, int) and 0 <= target < idx:
                lines.append(f"    E{idx} -.-> S{target + 1}")
    title = str(flow.get("title") or "核心业务流程").strip()
    return {
        "type": "mermaid",
        "title": title,
        "code": "\n".join(lines),
        "summary": f"{title}：" + " → ".join(summary_parts),
    }


def build_process_mermaid(process: Data) -> Data | None:
    """将功能挂载的标准业务流程（含步骤与驳回分支）确定性转为 Mermaid 流程图。"""
    steps = process.get("steps") or []
    if len(steps) < 2:
        return None
    lines, summary_parts = ["flowchart LR"], []
    for idx, step in enumerate(steps, 1):
        role = str(step.get("role") or "").strip()
        stype = str(step.get("type") or "").strip()
        cond = str(step.get("condition") or "").strip()
        label = _mermaid_label(cond or stype or f"步骤{idx}", f"步骤{idx}")
        text = f"{role}：{label}" if role else label
        summary_parts.append(f"{idx}. {text}")
        if "判断" in stype or "审批" in stype or step.get("reject"):
            lines.append(f'    S{idx}{{"{text}"}}')
        else:
            lines.append(f'    S{idx}["{text}"]')
    for idx, step in enumerate(steps, 1):
        if idx < len(steps):
            lines.append(f"    S{idx} --> S{idx + 1}")
        reject = _mermaid_label(step.get("reject") or "")
        if reject:
            lines.extend([f'    R{idx}["退回：{reject}"]', f"    S{idx} -.->|驳回| R{idx}"])
    title = str(process.get("name") or "业务流程").strip()
    return {
        "type": "mermaid",
        "title": title,
        "code": "\n".join(lines),
        "summary": f"{title}：" + " → ".join(summary_parts),
    }


def collect_flowcharts(
    payload: Data, features: dict[str, Data]
) -> tuple[list[Data], dict[str, list[Data]]]:
    """收集项目已确认流程与功能挂载流程：单域流程归入对应业务域，跨域流程归入总体描述。"""
    global_diagrams: list[Data] = []
    domain_diagrams: dict[str, list[Data]] = defaultdict(list)
    seen_titles: set[str] = set()
    for flow in payload.get("flows") or []:
        diagram = build_flow_mermaid(flow)
        if not diagram or diagram["title"] in seen_titles:
            continue
        seen_titles.add(diagram["title"])
        groups = {features[c]["group"] for c in (flow.get("features") or []) if c in features}
        if len(groups) == 1:
            domain_diagrams[next(iter(groups))].append(diagram)
        else:
            global_diagrams.append(diagram)
    for feature in payload["requirements"]:
        for process in feature.get("processes") or []:
            diagram = build_process_mermaid(process)
            if not diagram or diagram["title"] in seen_titles:
                continue
            seen_titles.add(diagram["title"])
            domain_diagrams[feature["group"]].append(diagram)
    return global_diagrams, domain_diagrams


def _channel_label(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return "待确认"
    return _CHANNEL_LABELS.get(text.lower(), text)


def _is_modal_page(name: str, nav_hidden: bool = False) -> bool:
    return bool(nav_hidden or _MODAL_PAGE_RE.search(name or ""))


def build_page_inventory(payload: Data) -> list[list[str]]:
    """汇总已发布原型页面与需求规划页面，自动排除弹窗/抽屉/对话框类页面。"""
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    proto_pages = (payload.get("prototype") or {}).get("pages") or []
    for page in proto_pages:
        title = str(page.get("title") or "").strip()
        if not title or _is_modal_page(title, bool(page.get("nav_hidden"))):
            continue
        channel = _channel_label(page.get("channel"))
        entries[(channel, title)] = {
            "channel": channel,
            "module": str(page.get("module") or "").strip() or "核心业务",
            "title": title,
            "features": [],
            "source": "已规划原型页",
        }
    for feature in payload["requirements"]:
        page_name = str(feature.get("page") or "").strip()
        if not page_name or _is_modal_page(page_name):
            continue
        terminals = feature.get("terminals") or []
        channel = _channel_label(terminals[0]) if terminals else "待确认"
        key = (channel, page_name)
        entry = entries.get(key)
        if entry is None:
            entry = {
                "channel": channel,
                "module": str(feature.get("group") or "核心业务"),
                "title": page_name,
                "features": [],
                "source": "功能规划页",
            }
            entries[key] = entry
        if feature["name"] not in entry["features"]:
            entry["features"].append(feature["name"])
    rows: list[list[str]] = []
    for idx, entry in enumerate(entries.values(), 1):
        desc = "、".join(entry["features"]) if entry["features"] else entry["source"]
        rows.append([f"页面 {idx:02d}", entry["channel"], entry["module"], entry["title"], desc])
    return rows
