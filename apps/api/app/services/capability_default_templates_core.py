"""默认能力模板数据（一）：通用数据读写类模板。

从 capability_service 拆出（行数与职责治理）：只放静态模板数据，不写库。
"""

from __future__ import annotations

from typing import Any

DEFAULT_TEMPLATES_CORE: list[dict[str, Any]] = [
    {
        "code": "CAP-EXPORT-DATA",
        "name": "导出数据",
        "action_key": "export",
        "category": "data_out",
        "description": "按对象、字段、格式和范围导出数据。",
        "module_path": "通用/能力模板/导出",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "商家", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "商家端"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "format"],
            "properties": {
                "object": {"type": "string", "title": "业务对象"},
                "format": {"type": "string", "enum": ["xlsx", "csv", "pdf"]},
                "fields": {"type": "array", "items": {"type": "string"}},
                "filter": {"type": "object"},
                "scope": {"type": "string", "enum": ["all", "department", "self", "custom"]},
                "permission": {"type": "string"},
                "batch_limit": {"type": "integer"},
                "async": {"type": "boolean"},
            },
        },
        "default_config": {"format": "xlsx", "scope": "all", "batch_limit": 10000, "async": True},
        "acceptance_template": [
            {
                "scenario": "导出{{object}}",
                "given": "有导出权限",
                "when": "提交导出",
                "then": "文件生成且字段和行数一致",
                "category": "main",
            },
            {
                "scenario": "无权限",
                "given": "没有导出权限",
                "when": "尝试导出",
                "then": "阻断并提示",
                "category": "permission",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 0.5, "frontend": 2, "backend": 3, "test": 1}
        },
        "rule_slots": [{"rule_type": "permission", "required": True}],
        "process_slots": [],
        "intent_patterns": ["导出", "下载", "生成Excel", "批量导出"],
        "examples": ["导出订单", "导出客户", "导出商品"],
    },
    {
        "code": "CAP-VIEW-LIST",
        "name": "查看列表",
        "action_key": "view_list",
        "category": "query",
        "description": "按筛选、排序和分页查看业务对象列表。",
        "module_path": "通用/能力模板/查询",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["用户", "管理员", "商家", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["小程序", "APP", "PC后台"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "columns"],
            "properties": {
                "object": {"type": "string"},
                "columns": {"type": "array", "items": {"type": "string"}},
                "filters": {"type": "array", "items": {"type": "string"}},
                "sort": {"type": "array", "items": {"type": "string"}},
                "pagination": {"type": "boolean"},
                "page_size": {"type": "integer"},
                "permission": {"type": "string"},
            },
        },
        "default_config": {"pagination": True, "page_size": 20},
        "acceptance_template": [
            {
                "scenario": "查看{{object}}列表",
                "given": "有查看权限",
                "when": "进入列表",
                "then": "按默认排序展示并支持分页",
                "category": "main",
            },
            {
                "scenario": "列表为空",
                "given": "无数据",
                "when": "查看列表",
                "then": "展示空状态",
                "category": "boundary",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 3, "test": 1}
        },
        "rule_slots": [{"rule_type": "permission", "required": True}],
        "process_slots": [],
        "intent_patterns": ["查看列表", "列表页", "查询列表", "订单列表"],
        "examples": ["查看订单列表", "查看客户列表"],
    },
    {
        "code": "CAP-VIEW-DETAIL",
        "name": "查看详情",
        "action_key": "view_detail",
        "category": "query",
        "description": "查看单条记录详情和关联信息。",
        "module_path": "通用/能力模板/查询",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["用户", "管理员", "商家"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["小程序", "APP", "PC后台"]},
        "config_schema": {
            "type": "object",
            "required": ["object"],
            "properties": {
                "object": {"type": "string"},
                "fields": {"type": "array", "items": {"type": "string"}},
                "permission": {"type": "string"},
            },
        },
        "default_config": {},
        "acceptance_template": [
            {
                "scenario": "查看{{object}}详情",
                "given": "记录存在且有权限",
                "when": "打开详情",
                "then": "展示对象详情",
                "category": "main",
            },
            {
                "scenario": "记录不存在",
                "given": "记录不存在",
                "when": "打开详情",
                "then": "提示不存在",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1}
        },
        "rule_slots": [{"rule_type": "permission", "required": True}],
        "process_slots": [],
        "intent_patterns": ["查看详情", "详情页", "查看详情页"],
        "examples": ["查看订单详情", "查看商品详情"],
    },
    {
        "code": "CAP-EDIT-RECORD",
        "name": "编辑记录",
        "action_key": "edit",
        "category": "mutation",
        "description": "修改业务对象的可编辑字段并保存。",
        "module_path": "通用/能力模板/编辑",
        "object_schema": {"type": "entity_ref", "examples": ["客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "商家", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "商家端"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "editable_fields"],
            "properties": {
                "object": {"type": "string"},
                "editable_fields": {"type": "array", "items": {"type": "string"}},
                "required_fields": {"type": "array", "items": {"type": "string"}},
                "validation_rules": {"type": "array", "items": {"type": "string"}},
                "permission": {"type": "string"},
                "audit_log": {"type": "boolean"},
                "optimistic_lock": {"type": "boolean"},
            },
        },
        "default_config": {"audit_log": True, "optimistic_lock": True},
        "acceptance_template": [
            {
                "scenario": "编辑{{object}}",
                "given": "有编辑权限",
                "when": "修改并保存",
                "then": "保存成功并写日志",
                "category": "main",
            },
            {
                "scenario": "并发修改",
                "given": "记录已被他人修改",
                "when": "保存",
                "then": "提示冲突",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "validation", "required": True},
            {"rule_type": "permission", "required": True},
        ],
        "process_slots": [],
        "intent_patterns": ["修改", "编辑", "更新", "维护"],
        "examples": ["修改客户", "修改商品", "编辑会员资料"],
    },
    {
        "code": "CAP-CHANGE-STATUS",
        "name": "变更状态",
        "action_key": "change_status",
        "category": "state",
        "description": "按状态机将业务对象从一个状态变更到另一个状态。",
        "module_path": "通用/能力模板/状态",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "商品", "会员", "工单"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "商家", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "商家端"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "from_states", "to_states"],
            "properties": {
                "object": {"type": "string"},
                "from_states": {"type": "array", "items": {"type": "string"}},
                "to_states": {"type": "array", "items": {"type": "string"}},
                "trigger": {"type": "string", "enum": ["manual", "schedule", "event", "approval"]},
                "condition": {"type": "string"},
                "permission": {"type": "string"},
                "side_effects": {"type": "array", "items": {"type": "string"}},
                "notify": {"type": "boolean"},
                "audit_log": {"type": "boolean"},
            },
        },
        "default_config": {"trigger": "manual", "notify": False, "audit_log": True},
        "acceptance_template": [
            {
                "scenario": "变更{{object}}状态",
                "given": "当前状态合法且有权限",
                "when": "变更状态",
                "then": "状态更新并执行副作用",
                "category": "main",
            },
            {
                "scenario": "非法状态流转",
                "given": "当前状态不在 from_states",
                "when": "变更",
                "then": "阻断并提示",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 2, "backend": 4, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "state_machine", "required": True},
            {"rule_type": "permission", "required": True},
        ],
        "process_slots": [{"step_type": "notification", "required": False}],
        "intent_patterns": ["上下架", "启用", "禁用", "冻结", "解冻", "变更状态"],
        "examples": ["修改商品上下架状态", "冻结会员", "订单状态变更"],
    },
    {
        "code": "CAP-CREATE-RECORD",
        "name": "新增记录",
        "action_key": "create",
        "category": "mutation",
        "description": "创建一条新的业务对象记录并校验必填字段。",
        "module_path": "通用/能力模板/新增",
        "object_schema": {"type": "entity_ref", "examples": ["订单", "客户", "商品", "会员"]},
        "role_schema": {"type": "role_ref", "examples": ["管理员", "商家", "员工"]},
        "terminal_schema": {"type": "terminal_ref", "examples": ["PC后台", "商家端"]},
        "config_schema": {
            "type": "object",
            "required": ["object", "fields"],
            "properties": {
                "object": {"type": "string"},
                "fields": {"type": "array", "items": {"type": "string"}},
                "required_fields": {"type": "array", "items": {"type": "string"}},
                "unique_keys": {"type": "array", "items": {"type": "string"}},
                "defaults": {"type": "object"},
                "validation_rules": {"type": "array", "items": {"type": "string"}},
                "permission": {"type": "string"},
                "audit_log": {"type": "boolean"},
            },
        },
        "default_config": {"audit_log": True},
        "acceptance_template": [
            {
                "scenario": "新增{{object}}",
                "given": "有新增权限且必填字段完整",
                "when": "提交新增",
                "then": "记录创建成功并返回编号",
                "category": "main",
            },
            {
                "scenario": "必填字段缺失",
                "given": "缺少必填字段",
                "when": "提交新增",
                "then": "阻断并提示缺失字段",
                "category": "exception",
            },
        ],
        "estimate_model": {
            "base": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 2}
        },
        "rule_slots": [
            {"rule_type": "validation", "required": True},
            {"rule_type": "permission", "required": True},
        ],
        "process_slots": [],
        "intent_patterns": ["新增", "创建", "添加", "新建"],
        "examples": ["新增商品", "新增客户", "创建订单"],
    },
]
