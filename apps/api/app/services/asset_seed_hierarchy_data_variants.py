"""冷启动种子数据：模块变体与行业解决方案清单。"""

from __future__ import annotations

from typing import Any

SEED_MODULE_VARIANTS: list[dict[str, Any]] = [
    {
        "code": "MV-EC-STORE-STD",
        "name": "电商前台交易模块（标准小程序版）",
        "diff_note": "覆盖标准 B2C 小程序商品浏览、购物车、下单、微信支付与原路退款全链路。",
        "tech_stack": ["微信小程序", "Vue3", "FastAPI", "PostgreSQL"],
        "items": [
            ("REQ-EC-GOODS", "商品与购物车", "required", 10),
            ("REQ-EC-CART", "商品与购物车", "required", 20),
            ("REQ-EC-COUPON", "商品与购物车", "optional", 30),
            ("REQ-EC-ORDER", "下单与支付", "required", 40),
            ("REQ-EC-WXPAY", "下单与支付", "required", 50),
            ("REQ-EC-REFUND", "下单与支付", "required", 60),
        ],
    },
    {
        "code": "MV-EC-MEMBER-STD",
        "name": "会员与营销增长模块（标准版）",
        "diff_note": "覆盖会员等级成长值、积分抵扣、秒杀拼团及可选分销推广能力。",
        "tech_stack": ["微信小程序", "FastAPI", "Redis"],
        "items": [
            ("REQ-EC-MEMBER", "会员体系", "required", 10),
            ("REQ-EC-POINTS", "会员体系", "optional", 20),
            ("REQ-EC-FLASH", "裂变营销", "optional", 30),
            ("REQ-EC-DIST", "裂变营销", "optional", 40),
        ],
    },
    {
        "code": "MV-COLD-ORDER-B2B",
        "name": "冷链 B2B 订货与温控模块（多温层版）",
        "diff_note": "针对生鲜冷链 B2B 场景强化授信下单、多温层拆单与车厢实时温湿度监控。",
        "tech_stack": ["微信小程序", "React", "FastAPI", "PostgreSQL", "IoT-MQTT"],
        "items": [
            ("REQ-COLD-TIER", "B2B 批量订货", "required", 10),
            ("REQ-COLD-CART", "B2B 批量订货", "required", 20),
            ("REQ-COLD-CUTOFF", "B2B 批量订货", "optional", 30),
            ("REQ-COLD-TEMP", "温控履约", "required", 40),
            ("REQ-COLD-WEIGH", "温控履约", "optional", 50),
        ],
    },
    {
        "code": "MV-COLD-DISPATCH-B2B",
        "name": "冷链排线与仓配调度模块（冷链专版）",
        "diff_note": "覆盖波次分拣、批次效期溯源、多温区智能排线与司机电子签收。",
        "tech_stack": ["React", "FastAPI", "PostgreSQL", "高德地图API"],
        "items": [
            ("REQ-COLD-WAVE", "仓配分拣", "required", 10),
            ("REQ-COLD-BATCH", "仓配分拣", "optional", 20),
            ("REQ-COLD-ROUTE", "智能排线", "required", 30),
            ("REQ-COLD-SIGN", "智能排线", "required", 40),
        ],
    },
    {
        "code": "MV-OA-APPROVAL-STD",
        "name": "企业流程审批引擎模块（标准版）",
        "diff_note": "提供可视化表单设计、多级会签路由、SLA 超时升级与标准单据中心。",
        "tech_stack": ["React", "FastAPI", "PostgreSQL", "钉钉/企微SDK"],
        "items": [
            ("REQ-OA-FORM", "表单与流程", "required", 10),
            ("REQ-OA-FLOW", "表单与流程", "required", 20),
            ("REQ-OA-SLA", "表单与流程", "optional", 30),
            ("REQ-OA-TICKET", "单据中心", "required", 40),
            ("REQ-OA-SEAL", "单据中心", "optional", 50),
        ],
    },
    {
        "code": "MV-OA-COLLAB-STD",
        "name": "组织架构与协同门户模块（标准版）",
        "diff_note": "覆盖多级组织 RBAC、企微/钉钉单点登录、统一待办箱与多渠道通知中心。",
        "tech_stack": ["React", "FastAPI", "PostgreSQL", "SSO-OIDC"],
        "items": [
            ("REQ-OA-ORG", "组织与权限", "required", 10),
            ("REQ-OA-SSO", "组织与权限", "optional", 20),
            ("REQ-OA-TODO", "消息与待办", "required", 30),
            ("REQ-OA-NOTIFY", "消息与待办", "required", 40),
        ],
    },
]


SEED_SOLUTIONS: list[dict[str, Any]] = [
    {
        "code": "SOL-B2C-ECOM",
        "industry_name": "零售电商",
        "name": "标准 B2C 电商小程序",
        "description": (
            "面向品牌零售与新消费客户的 B2C 小程序商城标准基线，"
            "涵盖商品交易、微信支付、会员积分与营销裂变，可按客户诉求一键裁剪可选能力。"
        ),
        "terminals": ["微信小程序", "管理后台"],
        "tech_stack": {
            "frontend": ["微信小程序", "React"],
            "backend": ["FastAPI", "PostgreSQL", "Redis"],
        },
        "module_variant_codes": ["MV-EC-STORE-STD", "MV-EC-MEMBER-STD"],
        "disabled_atom_codes": ["REQ-EC-DIST"],
        "rule_codes": ["RULE-PERMISSION-001", "RULE-AUDIT-LOG-001", "RULE-STATE-MACHINE-001"],
        "process_codes": ["PROC-ORDER-FULFILL"],
    },
    {
        "code": "SOL-COLD-B2B",
        "industry_name": "生鲜冷链",
        "name": "生鲜冷链 B2B 配送平台",
        "description": (
            "面向生鲜食材供应链与冷链城配企业的 B2B 订货与履约基线，"
            "支持多温层商品拆单、账期授信、波次分拣、智能排线与车厢温控追踪。"
        ),
        "terminals": ["客户订货小程序", "司机端小程序", "调度管理后台"],
        "tech_stack": {
            "frontend": ["微信小程序", "React"],
            "backend": ["FastAPI", "PostgreSQL", "IoT-MQTT"],
        },
        "module_variant_codes": ["MV-COLD-ORDER-B2B", "MV-COLD-DISPATCH-B2B"],
        "disabled_atom_codes": ["REQ-COLD-BATCH"],
        "rule_codes": ["RULE-PERMISSION-001", "RULE-VALIDATION-REQUIRED-001", "RULE-DATA-MASK-001"],
        "process_codes": ["PROC-ORDER-FULFILL"],
    },
    {
        "code": "SOL-ENT-OA",
        "industry_name": "企业协同",
        "name": "企业内部审批与协同平台",
        "description": (
            "面向中大型政企客户的内部流程审批与协同办公基线，"
            "覆盖可视化表单、多级会签、SLA 超时升级、组织权限与统一待办门户。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "tech_stack": {
            "frontend": ["React", "H5"],
            "backend": ["FastAPI", "PostgreSQL", "OIDC"],
        },
        "module_variant_codes": ["MV-OA-APPROVAL-STD", "MV-OA-COLLAB-STD"],
        "disabled_atom_codes": ["REQ-OA-SEAL"],
        "rule_codes": ["RULE-PERMISSION-001", "RULE-AUDIT-LOG-001", "RULE-DATA-MASK-001"],
        "process_codes": ["PROC-GENERIC-APPROVAL"],
    },
]
