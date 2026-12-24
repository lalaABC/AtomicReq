from __future__ import annotations

import re

from app.extract.classify_patterns import (
    _COMPANY_MARKERS,
    _DATA_MARKERS,
    _DOMAIN_RULES,
    _EXCLUSION_MARKERS,
    _MAY,
    _MUST,
    _NFR_MARKERS,
    _QUESTIONNAIRE_MARKERS,
    _QUOTE_STRONG,
    _SERVICE_MARKERS,
    _SHOULD,
    _TECH_MARKERS,
    _UNKNOWN,
    _is_status_list,
    _roles,
    _terminals,
    _verb_count,
)


def _scope(text: str) -> str:
    if re.search(r"本项目|本客户|贵司|贵公司|我们公司|按客户要求|合同约定|定制|甲方", text):
        return "project"
    if re.search(r"行业|医疗|教育|电商|餐饮|酒店|零售", text):
        return "industry"
    return "universal"


def _rule_type(text: str) -> str:
    if re.search(r"审批|会签|审核|复核|总监|经理|上级|主管", text):
        return "approval"
    if re.search(r"计算|比例|满.{0,8}减|积分|佣金|手续费|税率|折扣|金额|按.{0,12}发放", text):
        return "calculation"
    if re.search(r"校验|必填|格式|不超过|至少|最多|上限|下限|限制|不能|不得|禁止", text):
        return "validation"
    if re.search(r"权限|可见|仅.{0,8}可|角色|范围", text):
        return "permission"
    if re.search(r"超时|时限|自动|状态|小时|天|流程", text):
        return "process"
    return "policy"


def _modality(text: str) -> str:
    if _UNKNOWN.search(text):
        return "unknown"
    if _MUST.search(text):
        return "must"
    if _SHOULD.search(text):
        return "should"
    if _MAY.search(text):
        return "may"
    return "unknown"


def _req_type(text: str, rule_type: str) -> str:
    if _EXCLUSION_MARKERS.search(text):
        return "exclusion"
    if _NFR_MARKERS.search(text):
        return "nfr"
    if _DATA_MARKERS.search(text):
        return "data"
    return "functional"


def business_domain(text: str, module_path: str = "") -> str:
    combined = f"{text} {module_path}"
    if re.search(r"商机|线索|客户|公海|合同|销售", combined):
        return "crm"
    if re.search(r"审批|考勤|会议|通知|文件|表单|待办|日志|审计", combined):
        return "enterprise"
    if re.search(r"入职|转正|离职|招聘|人事", combined):
        return "hr"
    for domain, pattern in _DOMAIN_RULES:
        if pattern.search(combined):
            return domain
    return "other"


def _atom_subtype(text: str, domain: str) -> str:
    if _NFR_MARKERS.search(text):
        return "nfr"
    if _DATA_MARKERS.search(text) or domain == "data":
        return "data"
    for pattern, subtype in (
        (r"权限|角色|可见|数据范围", "permission"),
        (r"对接|接口|API|同步|第三方|SDK", "integration"),
        (r"密码|实名|认证|验证码|授权|手机号", "security"),
        (r"通知|推送|消息|提醒", "notification"),
        (r"配置|设置|模板|参数", "configuration"),
    ):
        if re.search(pattern, text, re.I):
            return subtype
    if domain == "content":
        return "content"
    if domain in {"trade", "payment", "fulfillment", "settlement"}:
        return "transaction"
    if domain == "member":
        return "member"
    return "functional"


def _process_subtype(text: str) -> str:
    if re.search(r"审批|会签|驳回|抄送|审批人", text):
        return "approval_flow"
    if re.search(r"订单|支付|退款|库存", text):
        return "order_flow"
    if re.search(r"发货|物流|配送|核销|履约|签收", text):
        return "fulfillment_flow"
    if re.search(r"售后|客服|工单|申诉", text):
        return "service_flow"
    if re.search(r"状态|流转|待审核|已审批|已到账", text):
        return "state_machine"
    if re.search(r"定时|每天|每日|每月|周期|自动执行", text):
        return "scheduled_flow"
    return "collaboration_flow"


def _rule_subtype(text: str, rule_type: str) -> str:
    if re.search(r"价格|定价|折扣|满.{0,8}减|优惠|加价|指导价", text):
        return "pricing"
    if re.search(r"结算|分账|佣金|提现|充值|发票|对账", text):
        return "settlement"
    if re.search(r"风控|防刷|冻结|欠款|限额|异常|黑名单", text):
        return "risk_control"
    if re.search(r"分销|直推|间推|收益|权益", text):
        return "permission"
    if re.search(r"通知|推送|消息|提醒", text):
        return "notification"
    if re.search(r"时限|超时|小时|工作日|天内|每月|每天", text):
        return "time_limit"
    return rule_type or "policy"


def _taxonomy_subtype(text: str) -> str:
    if _terminals(text):
        return "terminal"
    if _roles(text):
        return "role"
    if re.search(r"字段|状态|列表|单号|备注|菜单|图标|图片|文字|ID|编号", text):
        return "field_list"
    return "module"


def _non_requirement_subtype(text: str) -> str:
    if _QUESTIONNAIRE_MARKERS.search(text):
        return "questionnaire"
    if _TECH_MARKERS.search(text):
        return "technical"
    if _COMPANY_MARKERS.search(text):
        return "company_info"
    if _QUOTE_STRONG.search(text) or re.search(r"报价|价格|工时|合计", text):
        return "quote"
    if _SERVICE_MARKERS.search(text):
        return "service_item"
    if re.search(r"项目背景|方案|架构|合作流程|运维|实施", text):
        return "project_background"
    if _is_status_list(text):
        return "status_list"
    return "heading"


def _requirement_form(kind: str, text: str) -> str:
    if kind in {"non_requirement", "taxonomy", "unclear"}:
        return "unknown"
    for pattern, form in (
        (r"登录|注册|绑定|修改密码|重置|实名|认证|启用|禁用|提交.{0,8}申请", "behavior"),
        (r"计算|比例|金额|佣金|积分|合计", "calculation"),
        (r"校验|限制|上限|下限|不超过|至少|必填|格式", "validation"),
        (r"通知|推送|消息|提醒", "notification"),
        (r"对接|接口|同步|API|第三方", "integration"),
        (r"配置|设置|模板|参数", "configuration"),
        (r"权限|可见|角色|数据范围", "permission"),
        (r"状态|变为|流转|待审核|已审批|冻结|启用|禁用", "state_change"),
        (r"查询|搜索|筛选|检索|查看列表", "query"),
        (r"展示|显示|详情|列表|轮播", "display"),
    ):
        if re.search(pattern, text, re.I):
            return form
    return "behavior"


def _atomicity(kind: str, text: str, needs_review: bool) -> str:
    if kind != "atom":
        return "not_applicable"
    if needs_review or (_verb_count(text) >= 3 and len(text) >= 40) or len(text) > 80:
        return "coarse"
    return "atomic"


def classify_labels(
    kind: str, statement: str, module_path: str = "", rule_type: str = ""
) -> dict[str, str]:
    domain = business_domain(statement, module_path)
    if kind == "atom":
        subtype = _atom_subtype(statement, domain)
    elif kind == "business_process":
        subtype = _process_subtype(statement)
    elif kind == "business_rule":
        subtype = _rule_subtype(statement, rule_type)
    elif kind == "taxonomy":
        subtype = _taxonomy_subtype(statement)
    elif kind == "non_requirement":
        subtype = _non_requirement_subtype(statement)
    else:
        subtype = "unclear"
    return {
        "requirement_subtype": subtype,
        "business_domain": domain,
        "requirement_form": _requirement_form(kind, statement),
        "atomicity": _atomicity(kind, statement, kind == "atom" and False),
    }
