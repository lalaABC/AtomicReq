"""业务端识别：从需求文本与页面清单推断需要哪些端。

不引入额外模型调用。判定依据是关键词 + 页面 id 前缀约定：
- `M##` 移动端（小程序 / App）
- `A##` 管理后台
- `C##` 数据大屏

产出结构化方案，供人工确认后再生成。
"""

from __future__ import annotations

import re
from typing import Any

# 端定义：id 稳定，label 面向用户，prefix 是页面编号前缀约定。
# 全系统统一为三端：admin / mobile / screen。
ENDPOINTS: list[dict[str, str]] = [
    {"id": "mobile", "label": "移动端", "prefix": "M"},
    {"id": "admin", "label": "管理后台", "prefix": "A"},
    {"id": "screen", "label": "数据大屏", "prefix": "C"},
]

# 只对「移动端 vs 后台」给出可选说明；大屏按需出现，不强行列全
#
# 匹配规则：CJK 关键词按子串；ASCII 关键词按整词（见 _keyword_hit）。
# 不用裸「用户」——「用户管理后台」会被误判成需要移动端；用「用户端」代替。
_KEYWORDS: dict[str, list[str]] = {
    "mobile": [
        "用户端",
        "居民",
        "师生",
        "群众",
        "市民",
        "小程序",
        "miniapp",
        "app",
        "mobile",
        "移动端",
        "手机",
        "上报",
        "投诉",
        "申报",
        "预约",
        "扫码",
        "签到",
        "我的",
    ],
    "admin": [
        "后台",
        "管理",
        "管理员",
        "工作台",
        "审核",
        "审批",
        "工单",
        "派单",
        "统计",
        "报表",
        "台账",
        "配置",
        "权限",
        "角色",
        "组织",
        "部门",
        "console",
        "admin",
        "dashboard",
        "backoffice",
        "网页版",
        "门户",
        "网站",
        "portal",
        "desktop",
        "browser",
    ],
    "screen": ["大屏", "驾驶舱", "看板", "可视化", "监控", "指挥", "总览"],
}

_ASCII_WORD_CACHE: dict[str, re.Pattern[str]] = {}

# 否定线索：出现在关键词**同一分句的前缀**里，说明该词是被排除的。
# 实测反例：「只要一个管理后台，不要小程序」曾判成需要用户端。
_NEGATION_CUES = (
    "不要",
    "不需要",
    "不用",
    "无需",
    "无须",
    "不含",
    "不包括",
    "不包含",
    "去掉",
    "去除",
    "不做",
    "不涉及",
    "暂不",
    "先不",
    "别做",
    "勿",
    "无需",
    "没有",
    "免去",
    "不支持",
)
_CLAUSE_RE = re.compile(r"[，,。；;！!？?\n、]")


def _pattern_for(keyword: str) -> re.Pattern[str]:
    pattern = _ASCII_WORD_CACHE.get(keyword)
    if pattern is None:
        if keyword.isascii():
            # 整词匹配，避免 `app` 命中 Approval / mapping
            pattern = re.compile(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])")
        else:
            pattern = re.compile(re.escape(keyword))
        _ASCII_WORD_CACHE[keyword] = pattern
    return pattern


def _keyword_hit(keyword: str, haystack: str) -> bool:
    """关键词是否**正向**出现（未被否定）。

    对每个出现位置，取它所在分句里、紧邻关键词之前的一段，若含否定线索
    （「不要」「不需要」「去掉」…）则视为被排除；同一关键词在别处有正向
    出现仍算命中。
    """
    for match in _pattern_for(keyword).finditer(haystack):
        prefix = haystack[max(0, match.start() - 10) : match.start()]
        clause_prefix = _CLAUSE_RE.split(prefix)[-1]
        if any(cue in clause_prefix for cue in _NEGATION_CUES):
            continue
        return True
    return False


def _text_of(pages: list[dict]) -> str:
    parts = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        for key in ("name", "title", "module", "moduleTitle", "purpose"):
            if page.get(key):
                parts.append(str(page[key]))
        for field in ("layout", "data", "actions"):
            for row in page.get(field) or []:
                if isinstance(row, (list, tuple)):
                    parts.extend(str(c) for c in row)
    return " ".join(parts).lower()


def _has_prefix(pages: list[dict], prefix: str) -> bool:
    """页面清单里是否有该前缀的页面。空前缀表示该端没有前缀约定。"""
    if not prefix:
        return False
    return any(
        isinstance(p, dict) and str(p.get("id", "")).upper().startswith(prefix) for p in pages
    )


def detect_endpoints(text: str = "", pages: list[dict] | None = None) -> dict[str, Any]:
    """推断业务端方案。

    `text` 是需求原文；`pages` 是可选的页面清单（来自规划或规格解析）。
    两者都为空时返回全部 `needed: False`，并给出开放问题。
    """
    pages = pages or []
    haystack = (str(text or "") + " " + _text_of(pages)).lower()

    endpoints, reasons = _endpoint_results(haystack, pages)

    assumptions: list[str] = []
    # 有移动端与后台同时存在时，默认按「移动端优先」编排
    if reasons.get("mobile") and reasons.get("admin"):
        assumptions.append("移动端优先：先铺移动端主路径，再做后台管理")
    if not any(e["needed"] for e in endpoints):
        assumptions.append("需求较简略，默认先做管理后台单端")

    open_questions: list[str] = []
    if reasons.get("admin") and not reasons.get("mobile"):
        open_questions.append("是否还需要面向普通用户的移动端？")
    if reasons.get("mobile") and not reasons.get("admin"):
        open_questions.append("这些移动端页面是否需要配套的后台管理？")
    if "审批" in haystack or "审核" in haystack:
        open_questions.append("审批流程是否需要多级审批与回退？")
    if "权限" in haystack or "角色" in haystack:
        open_questions.append("角色与数据权限范围如何划分？")

    return {
        "endpoints": endpoints,
        "assumptions": assumptions,
        "openQuestions": open_questions,
    }


def _endpoint_results(
    haystack: str, pages: list[dict]
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    endpoints = []
    reasons = {}
    for spec in ENDPOINTS:
        prefix_hit = _has_prefix(pages, spec["prefix"])
        keyword_hits = [kw for kw in _KEYWORDS.get(spec["id"], []) if _keyword_hit(kw, haystack)]
        reason = (
            f"页面清单里出现了 {spec['prefix']}## 编号的页面"
            if prefix_hit
            else "需求提到：" + "、".join(keyword_hits[:3])
            if keyword_hits
            else ""
        )
        endpoints.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "needed": bool(reason),
                "reason": reason,
            }
        )
        if reason:
            reasons[spec["id"]] = reason
    return endpoints, reasons


def endpoint_prefix_map() -> dict[str, str]:
    """端 id 到页面编号前缀的映射，供技能与提示词引用。"""
    return {spec["id"]: spec["prefix"] for spec in ENDPOINTS}


def endpoint_for_page_id(page_id: str) -> str:
    """页面编号 → 业务端 id；无法判定时返回空串。

    用于「已确认方案」的服务端校验：确认时没勾的端，不该生成该前缀的页面。
    """
    prefix = str(page_id or "")[:1].upper()
    for spec in ENDPOINTS:
        if spec["prefix"] and spec["prefix"] == prefix:
            return spec["id"]
    return ""


def normalize_endpoints(raw: list[str] | None, *, strict: bool = False) -> list[str]:
    """把业务端列表规范化为标准英文 ID（admin / mobile / screen）。

    `client` 作为旧输入别名自动映射为 `mobile`。
    `strict=True` 时遇到未知端名（例如误传中文「PC后台」）直接抛 ValueError，
    防止服务端端点校验因交集为空而静默失效。
    """
    known = {spec["id"] for spec in ENDPOINTS}
    normalized: list[str] = []
    invalid: list[str] = []
    for item in raw or []:
        token = str(item or "").strip().lower()
        if not token:
            continue
        if token == "client":
            token = "mobile"
        if token in known:
            if token not in normalized:
                normalized.append(token)
        else:
            invalid.append(str(item).strip())
    if strict and invalid:
        raise ValueError(
            f"未知业务端：{', '.join(invalid[:5])}；仅支持标准端标识 admin / mobile / screen"
        )
    return normalized


def pages_outside_endpoints(pages: list[dict], allowed: list[str]) -> list[str]:
    """返回不属于 `allowed` 端的页面编号（用于拒绝越界生成）。

    传入非空 `allowed` 但包含非白名单端名时不再静默放行：
    - 若解析不到任何合法端，全部有归属端的页面都视为越界；
    - 合法端集合用于严格比对页面前缀。
    """
    if not allowed:
        return []
    allowed_set = set(normalize_endpoints(allowed, strict=False))
    offenders: list[str] = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        page_id = str(page.get("id") or "")
        owner = endpoint_for_page_id(page_id)
        if owner and owner not in allowed_set:
            offenders.append(page_id)
    return offenders
