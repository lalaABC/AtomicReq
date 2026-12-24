"""默认能力模板数据（二）：审批、通知、集成、支付等流程类模板。

从 capability_service 拆出（行数与职责治理）：只放静态模板数据，不写库。
"""

from __future__ import annotations

from typing import Any

DEFAULT_TEMPLATES_WORKFLOW: list[dict[str, Any]] = [
    {
        "code": "CAP-DELETE-RECORD",
        "name": "删除记录",
        "action_key": "delete",
        "category": "mutation",
        "description": "删除单条或批量业务对象记录，支持软删除和二次确认。",
        "module_path": "通用/能力模板/删除",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "商家"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "商家端"]},
        "config_schema": {
            "type": "object",
            "required": ["object"],
            "properties": {
                "object": {"type": "string"},
                "scope": {"type": "string", "enum": ["single", "batch"]},
                "soft_delete": {"type": "boolean"},
                "confirm_text": {"type": "string"},
                "cascade": {"type": "boolean"},
                "permission": {"type": "string"},
                "audit_log": {"type": "boolean"},
            },
        },
        "default_config": {"scope": "single", "soft_delete": True, "audit_log": True},
        "acceptance_template": [
            {
                "scenario": "删除{{object}}",
                "given": "记录存在且有删除权限",
                "when": "确认删除",
                "then": "记录按软删除策略移除且写审计日志",
                "category": "main",
            },
            {
                "scenario": "删除有关联的数据",
                "given": "记录存在下游关联",
                "when": "执行删除",
                "then": "按级联策略阻断或提示关联影响",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 0.5, "frontend": 2, "backend": 3, "test": 1}
        },
        "rule_slots": [{"rule_type": "permission", "required": True}],
        "process_slots": [{"step_type": "approval", "required": False}],
        "intent_patterns": ["删除", "移除", "清理"],
        "examples": ["删除商品", "删除客户", "批量删除订单"],
    },
    {
        "code": "CAP-IMPORT-DATA",
        "name": "导入数据",
        "action_key": "import",
        "category": "data_in",
        "description": "从文件批量导入业务对象，支持字段映射和错误策略。",
        "module_path": "通用/能力模板/导入",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "库存"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "运营", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "format"],
            "properties": {
                "object": {"type": "string"},
                "format": {"type": "string", "enum": ["xlsx", "csv"]},
                "field_mapping": {"type": "object"},
                "mode": {"type": "string", "enum": ["insert", "upsert"]},
                "error_policy": {"type": "string", "enum": ["abort", "skip", "collect"]},
                "permission": {"type": "string"},
                "async": {"type": "boolean"},
            },
        },
        "default_config": {"format": "xlsx", "mode": "insert", "error_policy": "collect"},
        "acceptance_template": [
            {
                "scenario": "导入{{object}}",
                "given": "文件格式正确且有导入权限",
                "when": "上传并提交导入",
                "then": "按映射写入并返回成功/失败明细",
                "category": "main",
            },
            {
                "scenario": "导入文件存在错误行",
                "given": "部分行字段非法",
                "when": "执行导入",
                "then": "按错误策略跳过或整批回滚并输出错误报告",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 5, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "validation", "required": True},
            {"rule_type": "permission", "required": True},
        ],
        "process_slots": [],
        "intent_patterns": ["导入", "批量导入", "Excel导入"],
        "examples": ["导入商品", "批量导入客户", "通过Excel导入库存"],
    },
    {
        "code": "CAP-APPROVE",
        "name": "审批",
        "action_key": "approve",
        "category": "approval",
        "description": "对业务对象或申请执行通过、驳回、会签等审批动作。",
        "module_path": "通用/能力模板/审批",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "退款", "采购", "请假"]},
        "role_schema": {"type": "role_ref", "examples": ["审批人", "管理员", "主管"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "APP"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "actions"],
            "properties": {
                "object": {"type": "string"},
                "actions": {"type": "array", "items": {"type": "string"}},
                "levels": {"type": "integer"},
                "approver_role": {"type": "string"},
                "condition": {"type": "string"},
                "notify": {"type": "boolean"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {"actions": ["approve", "reject"], "levels": 1, "notify": True},
        "acceptance_template": [
            {
                "scenario": "审批{{object}}",
                "given": "审批人有权限且单据待审批",
                "when": "提交审批意见",
                "then": "单据进入下一节点或完成审批并通知申请人",
                "category": "main",
            },
            {
                "scenario": "越级审批",
                "given": "当前节点不是审批人",
                "when": "尝试审批",
                "then": "阻断并提示无权限",
                "category": "permission",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "permission", "required": True},
            {"rule_type": "approval_threshold", "required": False},
        ],
        "process_slots": [{"step_type": "approval", "required": True}],
        "intent_patterns": ["审批", "审核", "会签", "驳回"],
        "examples": ["审批退款", "审核采购单", "审批请假"],
    },
    {
        "code": "CAP-NOTIFY",
        "name": "通知消息",
        "action_key": "notify",
        "category": "notification",
        "description": "按事件或定时规则向指定角色/终端发送通知。",
        "module_path": "通用/能力模板/通知",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "会员", "工单"]},
        "role_schema": {"type": "role_ref", "examples": ["用户", "管理员", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["小程序", "APP", "短信"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "channel"],
            "properties": {
                "object": {"type": "string"},
                "channel": {
                    "type": "string",
                    "enum": ["in_app", "sms", "wechat", "email", "push"],
                },
                "template": {"type": "string"},
                "trigger": {"type": "string", "enum": ["event", "schedule", "manual"]},
                "recipients": {"type": "array", "items": {"type": "string"}},
                "throttle_seconds": {"type": "integer"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {"channel": "in_app", "trigger": "event"},
        "acceptance_template": [
            {
                "scenario": "发送{{object}}通知",
                "given": "触发条件满足且接收人有效",
                "when": "执行通知",
                "then": "按渠道发送并记录发送结果",
                "category": "main",
            },
            {
                "scenario": "重复通知",
                "given": "同一事件在节流窗口内重复触发",
                "when": "再次发送",
                "then": "按节流策略合并或抑制",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 0.5, "frontend": 1, "backend": 3, "test": 1}
        },
        "rule_slots": [{"rule_type": "notification", "required": True}],
        "process_slots": [{"step_type": "notification", "required": False}],
        "intent_patterns": ["通知", "推送", "提醒", "发消息"],
        "examples": ["通知客户", "订单状态变更推送", "审批结果通知"],
    },
    {
        "code": "CAP-SYNC",
        "name": "同步数据",
        "action_key": "sync",
        "category": "integration",
        "description": "在内部对象与外部系统之间同步数据并处理冲突。",
        "module_path": "通用/能力模板/集成",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "库存", "商品", "客户"]},
        "role_schema": {"type": "role_ref", "examples": ["系统", "管理员", "运营"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "开放接口"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "source_system", "target_system"],
            "properties": {
                "object": {"type": "string"},
                "source_system": {"type": "string"},
                "target_system": {"type": "string"},
                "direction": {"type": "string", "enum": ["push", "pull", "bidirectional"]},
                "frequency": {"type": "string", "enum": ["realtime", "scheduled", "manual"]},
                "conflict_policy": {
                    "type": "string",
                    "enum": ["source_wins", "target_wins", "manual"],
                },
                "retry": {"type": "integer"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {"direction": "push", "frequency": "realtime", "retry": 3},
        "acceptance_template": [
            {
                "scenario": "同步{{object}}",
                "given": "源和目标系统可用",
                "when": "触发同步",
                "then": "数据按方向写入并记录同步结果",
                "category": "main",
            },
            {
                "scenario": "同步冲突",
                "given": "源和目标数据版本不一致",
                "when": "执行同步",
                "then": "按冲突策略处理并保留冲突记录",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 1, "backend": 5, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "validation", "required": True},
            {"rule_type": "permission", "required": True},
        ],
        "process_slots": [],
        "intent_patterns": ["同步", "对接", "回调", "推送数据"],
        "examples": ["同步库存", "对接订单", "回调支付结果"],
    },
    {
        "code": "CAP-PAY",
        "name": "支付",
        "action_key": "pay",
        "category": "financial",
        "description": "发起支付、选择渠道并处理支付回调与幂等。",
        "module_path": "通用/能力模板/支付",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "预约", "账单", "充值"]},
        "role_schema": {"type": "role_ref", "examples": ["用户", "客户", "会员"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["小程序", "APP", "PC后台"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "channels"],
            "properties": {
                "object": {"type": "string"},
                "amount_field": {"type": "string"},
                "channels": {"type": "array", "items": {"type": "string"}},
                "currency": {"type": "string"},
                "callback_required": {"type": "boolean"},
                "idempotency": {"type": "boolean"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {
            "channels": ["wechat", "alipay"],
            "currency": "CNY",
            "idempotency": True,
        },
        "acceptance_template": [
            {
                "scenario": "支付{{object}}",
                "given": "金额有效且支付渠道可用",
                "when": "发起支付并完成回调",
                "then": "支付状态更新且不重复记账",
                "category": "main",
            },
            {
                "scenario": "重复支付回调",
                "given": "同一支付单收到重复回调",
                "when": "处理回调",
                "then": "按幂等键忽略重复记账",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 6, "test": 3}
        },
        "rule_slots": [
            {"rule_type": "permission", "required": True},
            {"rule_type": "idempotency", "required": True},
        ],
        "process_slots": [{"step_type": "notification", "required": False}],
        "intent_patterns": ["支付", "付款", "在线支付", "收银台"],
        "examples": ["支付订单", "支付预约费用", "订单在线支付"],
    },
    {
        "code": "CAP-REFUND",
        "name": "退款",
        "action_key": "refund",
        "category": "financial",
        "description": "按退款策略发起退款、审批并回写支付状态。",
        "module_path": "通用/能力模板/退款",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "预约", "账单"]},
        "role_schema": {"type": "role_ref", "examples": ["用户", "客服", "管理员"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["小程序", "PC后台"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "amount_policy"],
            "properties": {
                "object": {"type": "string"},
                "amount_policy": {
                    "type": "string",
                    "enum": ["full", "partial", "by_rule"],
                },
                "channels": {"type": "array", "items": {"type": "string"}},
                "approval_required": {"type": "boolean"},
                "reason_required": {"type": "boolean"},
                "notify": {"type": "boolean"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {
            "amount_policy": "full",
            "approval_required": False,
            "reason_required": True,
            "notify": True,
        },
        "acceptance_template": [
            {
                "scenario": "退款{{object}}",
                "given": "原支付成功且退款金额合法",
                "when": "发起退款并审批通过",
                "then": "退款成功并回写订单/支付状态",
                "category": "main",
            },
            {
                "scenario": "超额退款",
                "given": "退款金额大于可退金额",
                "when": "提交退款",
                "then": "阻断并提示可退金额",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 5, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "permission", "required": True},
            {"rule_type": "approval_threshold", "required": False},
        ],
        "process_slots": [{"step_type": "approval", "required": False}],
        "intent_patterns": ["退款", "退单", "原路退回"],
        "examples": ["订单退款", "退款申请", "取消订单并退款"],
    },
]
