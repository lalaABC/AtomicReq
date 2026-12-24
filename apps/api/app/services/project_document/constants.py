"""Public constants for the project document projection."""

from __future__ import annotations

import re
from typing import Literal

ExportAudience = Literal["customer", "internal"]
ExportFormat = Literal["docx", "xlsx", "md"]

ESTIMATE_ROLES: tuple[str, ...] = ("product", "design", "frontend", "backend", "test")
ROLE_LABELS: dict[str, str] = {
    "product": "产品",
    "design": "设计",
    "frontend": "前端",
    "backend": "后端",
    "test": "测试",
}
STEP_TYPE_LABELS: dict[str, str] = {
    "requirement": "需求节点",
    "approval": "审批节点",
    "notification": "通知节点",
    "decision": "判断节点",
    "handoff": "交接节点",
}
RULE_TYPE_LABELS: dict[str, str] = {
    "process": "流程规则",
    "approval": "审批规则",
    "validation": "校验规则",
    "calculation": "计算规则",
    "permission": "权限规则",
    "policy": "策略规则",
}
ACCEPTANCE_CATEGORY_LABELS: dict[str, str] = {
    "main": "主流程",
    "exception": "异常分支",
    "boundary": "边界条件",
    "negative": "反向校验",
    "performance": "性能",
    "reliability": "可靠性",
    "security": "安全",
    "usability": "易用性",
    "compatibility": "兼容性",
    "maintainability": "可维护性",
    "other": "其他",
}
STAGE_LABELS: dict[str, str] = {
    "lead": "需求沟通",
    "qualified": "需求沟通",
    "scoping": "方案确认",
    "quoted": "方案确认",
    "revising": "方案确认",
    "prototyping": "原型预览",
    "review": "待工时评审",
    "pending_review": "待工时评审",
    "approved": "已批准锁版",
    "archived": "已归档",
    "locked": "已锁版",
}

TERM_SPLIT_RE = re.compile(r"[,，、/|;；]+")
_SPACE_RE = re.compile(r"\s+")
_BRIEF_LIMIT = 48
_TEXT_KEYS = ("description", "name", "text", "label", "title", "value", "statement")
