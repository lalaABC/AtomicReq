"""Seed curated atom relationships used as optional recommendations in project assembly.

Run:
    uv run python -m app.cli.seed_relations
"""

from __future__ import annotations

import json

from sqlmodel import Session, col, select

from app.core.db import create_all, engine
from app.core.tenancy import ensure_default_tenant, init_db
from app.models import Atom, AtomDependency, AtomVersion

RELATIONS = [
    # Account / login / registration
    (
        "REQ-GEN-AUTH-SMS",
        "REQ-GEN-AUTH-REGISTER",
        "shared",
        0.95,
        True,
        "新用户需先完成注册",
        "手机号验证码登录要求账号已存在",
    ),
    (
        "REQ-GEN-AUTH-PWD",
        "REQ-GEN-AUTH-REGISTER",
        "shared",
        0.90,
        True,
        "新用户需先注册",
        "账号密码登录要求账号已存在",
    ),
    (
        "REQ-GEN-AUTH-WECHAT",
        "REQ-GEN-AUTH-REGISTER",
        "shared",
        0.60,
        False,
        None,
        "微信授权登录可以自动创建账号，不强制先注册",
    ),
    (
        "REQ-GEN-AUTH-REGISTER",
        "REQ-GEN-AUTH-SMS",
        "shared",
        0.85,
        False,
        None,
        "手机号注册依赖短信验证码能力",
    ),
    ("REQ-GEN-AUTH-FORGOT", "REQ-GEN-SMS", "shared", 0.90, True, None, "找回密码依赖短信验证码"),
    (
        "REQ-GEN-AUTH-CHANGE-PWD",
        "REQ-GEN-AUTH-PWD",
        "shared",
        0.70,
        False,
        None,
        "修改密码与账号密码登录属于同一账号安全闭环",
    ),
    # Wallet
    (
        "REQ-GEN-WALLET-RECHARGE",
        "REQ-GEN-WITHDRAW",
        "shared",
        0.90,
        True,
        None,
        "充值和提现同属余额闭环，强关联",
    ),
    (
        "REQ-GEN-WITHDRAW",
        "REQ-GEN-WALLET-RECHARGE",
        "shared",
        0.90,
        False,
        None,
        "提现不强制要求充值，余额也可能来自交易",
    ),
    (
        "REQ-GEN-WALLET-RECHARGE",
        "REQ-GEN-PAY-WECHAT",
        "alternative",
        0.90,
        False,
        "选择微信支付时",
        "充值需要支付渠道",
    ),
    (
        "REQ-GEN-WALLET-RECHARGE",
        "REQ-GEN-PAY-ALIPAY",
        "alternative",
        0.90,
        False,
        "选择支付宝支付时",
        "充值需要支付渠道",
    ),
    (
        "REQ-GEN-WITHDRAW",
        "REQ-GEN-ACCOUNT-REALNAME",
        "shared",
        0.90,
        True,
        None,
        "提现需要实名认证，满足资金合规要求",
    ),
    # Orders / payment / delivery
    (
        "REQ-GEN-ORDER-CREATE",
        "REQ-GEN-GOODS",
        "shared",
        0.95,
        True,
        None,
        "下单需要商品或服务信息",
    ),
    (
        "REQ-GEN-ORDER-SHIP",
        "REQ-GEN-ORDER-CREATE",
        "shared",
        0.95,
        True,
        None,
        "发货依赖已创建的订单",
    ),
    ("REQ-GEN-INVOICE", "REQ-GEN-ORDER-CREATE", "shared", 0.90, True, None, "开票依赖已完成订单"),
    (
        "REQ-GEN-ORDER-CREATE",
        "REQ-GEN-PAY-WECHAT",
        "conditional",
        0.80,
        False,
        "线上支付时",
        "订单支付可选微信支付",
    ),
    (
        "REQ-GEN-ORDER-CREATE",
        "REQ-GEN-PAY-ALIPAY",
        "conditional",
        0.80,
        False,
        "线上支付时",
        "订单支付可选支付宝",
    ),
    # Content
    (
        "REQ-GEN-CONTENT-COMMENT",
        "REQ-GEN-CONTENT-REVIEW",
        "shared",
        0.85,
        True,
        None,
        "评论需要内容审核能力",
    ),
    (
        "REQ-GEN-CONTENT-FAVORITE",
        "REQ-GEN-AUTH-SMS",
        "conditional",
        0.70,
        False,
        "需要登录时",
        "收藏通常要求用户登录",
    ),
    (
        "REQ-GEN-CONTENT-SHARE",
        "REQ-GEN-AUTH-SMS",
        "conditional",
        0.60,
        False,
        "需要登录时",
        "分享通常要求用户登录",
    ),
    # Booking
    ("REQ-GEN-BOOKING", "REQ-GEN-SCHEDULE", "shared", 0.90, True, None, "预约依赖可预约的排班"),
    ("REQ-GEN-SCHEDULE", "REQ-GEN-STORE", "shared", 0.85, True, None, "排班依赖门店信息"),
    (
        "REQ-GEN-CHECKIN",
        "REQ-GEN-BOOKING",
        "conditional",
        0.80,
        False,
        "到店核销场景",
        "签到通常关联预约单",
    ),
    # IAM
    (
        "REQ-GEN-IAM-DATA-SCOPE",
        "REQ-GEN-IAM-ORG",
        "shared",
        0.90,
        True,
        None,
        "数据范围权限依赖组织架构",
    ),
    (
        "REQ-GEN-IAM-EMPLOYEE",
        "REQ-GEN-IAM-ORG",
        "shared",
        0.85,
        True,
        None,
        "员工账号管理依赖组织架构",
    ),
]


def _published_version(session: Session, atom: Atom) -> AtomVersion | None:
    if atom.current_version_id:
        current = session.get(AtomVersion, atom.current_version_id)
        if current is not None and current.status == "published":
            return current
    return session.exec(
        select(AtomVersion)
        .where(AtomVersion.atom_id == atom.id, AtomVersion.status == "published")
        .order_by(col(AtomVersion.published_at).desc(), col(AtomVersion.created_at).desc())
    ).first()


def seed_relations() -> dict:
    create_all()
    summary = {"created": 0, "updated": 0, "skipped": 0, "missing": []}
    with Session(engine) as session:
        init_db(session)
        tenant = ensure_default_tenant(session)
        atoms = {
            atom.code: atom
            for atom in session.exec(select(Atom).where(Atom.tenant_id == tenant.id)).all()
        }
        for (
            source_code,
            target_code,
            rel_type,
            strength,
            auto_include,
            condition,
            rationale,
        ) in RELATIONS:
            source_atom = atoms.get(source_code)
            target_atom = atoms.get(target_code)
            if source_atom is None or target_atom is None:
                summary["missing"].append({"source": source_code, "target": target_code})
                continue
            source_version = _published_version(session, source_atom)
            target_version = _published_version(session, target_atom)
            if source_version is None or target_version is None:
                summary["skipped"] += 1
                continue
            existing = session.exec(
                select(AtomDependency).where(
                    AtomDependency.source_version_id == source_version.id,
                    AtomDependency.target_atom_id == target_atom.id,
                )
            ).first()
            if existing is None:
                session.add(
                    AtomDependency(
                        source_version_id=source_version.id,
                        target_atom_id=target_atom.id,
                        target_version_id=target_version.id,
                        type=rel_type,
                        condition=condition,
                        strength=strength,
                        auto_include=auto_include,
                        source="curated",
                        rationale=rationale,
                    )
                )
                summary["created"] += 1
            else:
                existing.type = rel_type
                existing.target_version_id = target_version.id
                existing.condition = condition
                existing.strength = strength
                existing.auto_include = auto_include
                existing.source = "curated"
                existing.rationale = rationale
                existing.status = "active"
                session.add(existing)
                summary["updated"] += 1
        session.commit()
    return summary


def main() -> None:
    summary = seed_relations()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
