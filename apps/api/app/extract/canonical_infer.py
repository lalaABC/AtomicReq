"""推断模块路径、终端、角色、业务域、工时估算与验收准则。"""

from __future__ import annotations

import re
from typing import Any

from app.extract.canonical_lexicon import (
    _ACCEPTANCE,
    _ESTIMATE_MODIFIERS,
    _LOCATOR_LIKE,
    role_of,
    terminal_of,
)
from app.extract.classify_labels import business_domain
from app.extract.p0_enrich import DOMAIN_ESTIMATES


def _infer_module(
    path: list[str], source_title: str, statement: str, domain: str
) -> tuple[str, bool]:
    components = [component for component in path[:-1] if component]
    if components and components[0] == source_title and len(components) > 1:
        components = components[1:]
    if len(components) >= 2 and not re.match(
        r"^(?:[一二三四五六七八九十]+、|[（(][一二三四五六七八九十\d]+[)）]|\d+[.、])",
        components[0],
    ):
        components = components[1:]
    cleaned = []
    for component in components:
        component = re.sub(
            r"^(?:[一二三四五六七八九十]+、|[（(][一二三四五六七八九十\d]+[)）]|\d+[.、])\s*",
            "",
            component,
        ).strip()
        component = re.sub(r"(?:模块|功能)$", "", component).strip()
        if (
            not component
            or _LOCATOR_LIKE.match(component)
            or component in {"业务模块详细设计", "功能清单", "需求清单"}
        ):
            continue
        if terminal_of(component):
            continue
        cleaned.append(component)
    if cleaned:
        return " / ".join(cleaned[-3:]), True
    fallback = {
        "account": "账号/登录",
        "iam": "权限/组织",
        "crm": "CRM/客户",
        "content": "内容/资讯",
        "trade": "交易/订单",
        "payment": "支付/收款",
        "fulfillment": "履约/配送",
        "settlement": "结算/对账",
        "member": "会员/权益",
        "booking": "预约/时段",
        "education": "教育/教学",
        "medical": "医疗/就诊",
        "enterprise": "企业/审批",
        "store": "门店/商家",
        "data": "数据/报表",
        "integration": "集成/接口",
        "hr": "人力/人事",
    }.get(domain, "通用/功能")
    return fallback, False


def _terminal_from(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    mapped = terminal_of(value)
    if mapped:
        return mapped
    if re.search(r"商家|商户|门店|供应商", value) and re.search(r"端|系统|平台", value):
        return "商家端"
    if re.search(r"员工|师傅|司机|骑手", value) and re.search(r"端|APP|系统", value):
        return "APP"
    return "PC后台" if re.search(r"系统$|平台$|后台$", value) else ""


def _infer_terminal(row: dict[str, Any], path: list[str], context: str) -> tuple[str, bool]:

    raw_terminal = str(row.get("终端") or "").strip()
    for value in [*path, raw_terminal]:
        terminal = _terminal_from(value)
        if terminal:
            return terminal, terminal != raw_terminal
    terminal = terminal_of(context)
    if terminal:
        return terminal, True
    for terminal, pattern in (
        ("APP", r"员工|师傅|司机|骑手"),
        ("PC后台", r"后台|管理端|平台端|系统管理"),
        ("小程序", r"小程序"),
    ):
        if re.search(pattern, context):
            return terminal, True
    return "通用", True


def _infer_role(
    row: dict[str, Any], path: list[str], context: str, terminal: str
) -> tuple[str, bool]:
    path_text = " ".join(path)
    if re.search(r"商家|商户|门店|供应商", path_text):
        return "商家", True
    if re.search(r"员工|师傅|司机|骑手", path_text):
        return "员工", True
    if re.search(r"系统管理|用户管理|角色|权限|后台|管理端|平台管理|审核", path_text):
        return "管理员", True
    raw_role = str(row.get("角色") or "").strip()
    for value in [*path, raw_role]:
        role = role_of(value)
        if role:
            return role, role != raw_role
    role = role_of(context)
    if role:
        return role, True
    fallback = {
        "PC后台": "管理员",
        "PC网站": "用户",
        "商家端": "商家",
        "APP": "员工" if re.search(r"员工|师傅|司机|骑手", context) else "用户",
        "PDA": "员工",
        "小程序": "用户",
        "H5": "用户",
        "服务端": "系统",
        "大屏": "管理员",
        "通用": "用户",
    }
    return fallback.get(terminal, "用户"), True


def _infer_terminal_and_role(
    row: dict[str, Any],
    path: list[str],
    statement: str,
    module: str,
) -> tuple[str, str, bool, bool]:
    context = " ".join([*path, row.get("来源文件", ""), statement, module])
    terminal, terminal_inferred = _infer_terminal(row, path, context)
    role, role_inferred = _infer_role(row, path, context, terminal)
    return terminal, role, terminal_inferred, role_inferred


def _estimate(domain: str, action: str, statement: str) -> dict[str, int]:
    base = dict(DOMAIN_ESTIMATES.get(domain, DOMAIN_ESTIMATES["other"]))
    modifier = _ESTIMATE_MODIFIERS.get(action, {})
    for key, value in modifier.items():
        base[key] = base.get(key, 0) + value
    if len(statement) > 80:
        base["backend"] += 2
        base["test"] += 1
    if any(word in statement for word in ("权限", "审批", "状态", "流程")):
        base["backend"] += 1
        base["test"] += 1
    return base


def _acceptance(action: str, statement: str) -> list[dict[str, str]]:
    then = _ACCEPTANCE.get(action, "操作成功后有明确反馈；失败时有可理解的错误提示")
    result = [
        {
            "scenario": "主流程",
            "given": "前置条件和权限满足",
            "when": statement,
            "then": then,
            "category": "main",
        }
    ]
    if any(word in statement for word in ("校验", "必填", "不能", "不得", "限制", "超过", "权限")):
        result.append(
            {
                "scenario": "异常/校验",
                "given": "输入或状态不满足规则",
                "when": statement,
                "then": "系统阻断操作并给出明确提示，不产生脏数据",
                "category": "exception",
            }
        )
    return result


def _conditions(statement: str) -> tuple[list[str], list[str]]:
    conditions: list[str] = []
    rules: list[str] = []
    for part in re.split(r"[，,；;。]", statement):
        part = part.strip()
        if not part:
            continue
        if re.search(
            r"如果|当|若|一旦|超过|至少|最多|不超过|不低于|不高于|满.{0,6}(?:减|送|赠)|"
            r"必须|不得|禁止|只能|仅|上限|下限|阈值|默认|自动|需.{0,8}(?:审批|审核)|"
            r"权限|可见范围|状态变为|校验",
            part,
        ):
            if re.search(r"必须|不得|禁止|只能|仅|默认|自动|上限|下限|阈值|校验", part):
                rules.append(part)
            else:
                conditions.append(part)
    return conditions, rules


def _quality(
    statement: str,
    module: str,
    module_from_context: bool,
    role: str,
    terminal: str,
    role_inferred: bool,
    terminal_inferred: bool,
    domain: str,
    reasons: list[str],
) -> float:
    score = 0.5
    if 6 <= len(statement) <= 100:
        score += 0.1
    if module and module != "通用/功能":
        score += 0.12 if module_from_context else 0.04
    if role and role not in {"", "系统"}:
        score += 0.08 if not role_inferred else 0.03
    if terminal and terminal != "通用":
        score += 0.08 if not terminal_inferred else 0.03
    if domain != "other":
        score += 0.08
    if reasons:
        score -= min(0.3, 0.08 * len(reasons))
    return round(max(0.0, min(1.0, score)), 3)


_DOMAIN_HINTS: list[tuple[str, re.Pattern[str]]] = [
    ("fulfillment", re.compile(r"物流|快递|运单|配送|派送|履约|签收|发货|仓储|仓库|盘点")),
    ("settlement", re.compile(r"结算|对账|分账|佣金|提现|账单|收益|返佣")),
    ("payment", re.compile(r"支付|收款|付款|退款|缴费|支付方式|收银")),
    ("booking", re.compile(r"预约|预订|挂号|时段|排班|档期")),
    ("member", re.compile(r"会员|积分|储值|等级|权益")),
    ("crm", re.compile(r"客户|商机|线索|公海|合同|跟进|销售")),
    ("iam", re.compile(r"角色|权限|组织|部门|用户管理|数据范围")),
    ("account", re.compile(r"账号|登录|注册|密码|验证码|实名|认证")),
    ("enterprise", re.compile(r"审批|考勤|会议|待办|工单|流程|通知|公告")),
    ("trade", re.compile(r"订单|商品|购物车|采购|下单|价格|库存|规格|退换")),
    ("content", re.compile(r"内容|资讯|文章|轮播|评价|评论|图集|视频")),
    ("data", re.compile(r"报表|统计|看板|数据分析|导出|汇总")),
    ("integration", re.compile(r"接口|同步|对接|第三方|API|SDK")),
    ("store", re.compile(r"门店|商家|商户|店铺|加盟")),
    ("medical", re.compile(r"医疗|患者|病历|就诊|护理|康养")),
    ("education", re.compile(r"教育|课程|学员|班级|教学|题库")),
    ("hr", re.compile(r"招聘|入职|离职|人事|薪资|绩效")),
]


def _infer_domain(module: str, statement: str, fallback_path: str) -> str:
    combined = f"{module} {statement} {fallback_path}"
    for domain, pattern in _DOMAIN_HINTS:
        if pattern.search(module) or pattern.search(statement):
            return domain
    return business_domain(statement, combined)
