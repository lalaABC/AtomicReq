"""Seed atom families and reusable composition templates.

Families are the navigation/organization layer above atoms. Templates are the
composition layer: a bundle of pinned atom versions that can be instantiated
into a project in one step.
"""

from __future__ import annotations

import json

from sqlmodel import Session

from app.cli.seed_families_helpers import assign_atoms, seed_families, seed_templates
from app.core.actor import Actor
from app.core.db import create_all, engine
from app.core.tenancy import ensure_default_tenant, init_db

TEMPLATES: list[dict] = [
    {
        "code": "TPL-LOGIN-WECHAT-SMS",
        "name": "登录-微信+手机号",
        "description": "同时需要微信授权登录和手机号验证码登录的项目。",
        "items": [
            ("REQ-GEN-AUTH-WECHAT", "required", "login", True),
            ("REQ-GEN-AUTH-SMS", "required", "login", True),
        ],
    },
    {
        "code": "TPL-LOGIN-ONE-OF",
        "name": "登录-三选一",
        "description": "微信 / 手机号 / 账号密码三种登录方式选一种，默认微信。",
        "items": [
            ("REQ-GEN-AUTH-WECHAT", "alternative", "login_method", True),
            ("REQ-GEN-AUTH-SMS", "alternative", "login_method", False),
            ("REQ-GEN-AUTH-PWD", "alternative", "login_method", False),
        ],
    },
    {
        "code": "TPL-EC-STANDARD",
        "name": "标准电商小程序",
        "description": "登录、商品、购物车、下单、支付、退款、优惠券、地址、订单的基础组合。",
        "items": [
            ("REQ-GEN-AUTH-WECHAT", "required", "login", True),
            ("REQ-GEN-AUTH-SMS", "required", "login", True),
            ("REQ-GEN-GOODS", "required", "trade", True),
            ("REQ-EC-CART", "required", "trade", True),
            ("REQ-GEN-ORDER-CREATE", "required", "trade", True),
            ("REQ-GEN-PAY-WECHAT", "required", "trade", True),
            ("REQ-EC-REFUND", "required", "trade", True),
            ("REQ-EC-COUPON", "required", "trade", True),
            ("REQ-GEN-ACCOUNT-ADDRESS", "required", "trade", True),
            ("REQ-GEN-ORDER-MANAGE", "required", "trade", True),
        ],
    },
    {
        "code": "TPL-BIZ-APPROVAL",
        "name": "企业审批基础包",
        "description": "审批流、动态表单、待办、操作日志、员工账号的基础组合。",
        "items": [
            ("REQ-BIZ-APPROVAL", "required", "approval", True),
            ("REQ-GEN-FORM-DYNAMIC", "required", "approval", True),
            ("REQ-GEN-TODO", "required", "approval", True),
            ("REQ-GEN-AUDIT-OPLOG", "required", "approval", True),
            ("REQ-GEN-IAM-EMPLOYEE", "required", "approval", True),
        ],
    },
]


def seed() -> dict:
    create_all()
    summary = {
        "families_created": 0,
        "families_existing": 0,
        "atoms_assigned": 0,
        "templates_created": 0,
        "templates_existing": 0,
    }
    with Session(engine) as session:
        init_db(session)
        tenant = ensure_default_tenant(session)
        actor = Actor(
            user_id="family-seed",
            tenant_id=tenant.id,
            role="admin",
            name="Family Seed",
        )
        family_by_code = seed_families(session, tenant.id, actor, summary)
        assign_atoms(session, tenant.id, family_by_code, summary)
        seed_templates(session, tenant.id, actor, TEMPLATES, summary)
    return summary


def main() -> None:
    print(json.dumps(seed(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
