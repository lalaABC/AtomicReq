"""通用轻量展示与静态 H5 标准需求种子（走正规资产发布流程）。

运行：
    PYTHONPATH=apps/api .venv/bin/python -m app.cli.seed_static_display
"""

from __future__ import annotations

import json

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.db import create_all, engine
from app.core.rls_context import bind_tenant
from app.core.taxonomy import family_code_for_module
from app.core.tenancy import ensure_default_tenant
from app.models import Atom
from app.schemas.atom import AtomCreate
from app.services import family_service
from app.services.atom_version_service import publish_version
from app.services.atom_write_service import create_atom

STATIC_DISPLAY_ATOMS: list[dict] = [
    {
        "code": "REQ-GEN-STATIC-PAGE",
        "name": "静态单页信息展示",
        "aliases": ["静态H5", "静态单页", "展示单页", "H5落地页", "宣传展示页"],
        "module": "通用/内容/展示",
        "statement": (
            "面向公开访客提供免登录、免后台的纯静态单页展示，自适应主流手机与桌面屏幕，"
            "所有页面文案与内容通过静态配置文件维护并随发版生效。"
        ),
        "terminals": ["客户 H5", "H5", "微信小程序", "PC Web 管理后台"],
        "roles": ["访客", "查看信息的顾客"],
        "rules": [
            "公开访问免登录，打开链接即可完整浏览首屏及全部静态内容",
            "页面文案与数据集中在静态配置文件维护，更新走人工替换并重新发布，不提供管理后台",
            "页面适配主流手机屏幕宽度，无横向溢出与乱码",
        ],
        "exclusions": ["不包含后台管理系统与在线编辑功能", "不包含账号登录与支付交易"],
        "estimate": {"product": 0.5, "design": 1.0, "frontend": 2.0, "backend": 0.0, "test": 0.5},
        "acceptance": [
            (
                "手机端正常打开静态展示页",
                "页面已按客户上线前提供的静态内容完成发布",
                "访客在微信或手机浏览器打开页面链接",
                "免登录直接完整展示页面内容，排版自适应且无报错空白",
                "main",
            ),
            (
                "静态配置更新生效",
                "维护人员更新静态内容配置并完成重新发布",
                "访客刷新页面链接",
                "页面展示更新后的最新内容",
                "main",
            ),
        ],
    },
    {
        "code": "REQ-GEN-PRICE-LIST",
        "name": "分类价格与价目清单展示",
        "aliases": ["价目表", "价格展示", "商品报价单", "售价清单", "报价展示"],
        "module": "通用/内容/展示",
        "statement": (
            "按品类与规格分组展示固定价目清单，清晰标注单价、计量单位与本次价格生效日期，"
            "无报价条目自动隐藏并保留页面基础提示。"
        ),
        "terminals": ["客户 H5", "H5", "微信小程序"],
        "roles": ["访客", "查看价格的顾客"],
        "rules": [
            "按品类与规格清晰分组展示单价与计量单位，具体价格数值由客户上线前提供",
            "页面顶部标明本次价格生效日期及以门店实际为准提示",
            "某规格暂无报价时隐藏该行，全部暂无报价时展示友好提示不出现空白页",
        ],
        "exclusions": ["不包含在线下单与支付", "不包含实时动态调价接口"],
        "estimate": {"product": 0.5, "design": 1.0, "frontend": 2.0, "backend": 0.0, "test": 0.5},
        "acceptance": [
            (
                "按品类规格正确展示价目表",
                "已配置至少一个品类及规格的静态报价数据",
                "顾客打开价目页面",
                "准确展示生效日期、分组品类、规格、单价及计量单位",
                "main",
            ),
            (
                "空报价项友好兜底",
                "部分或全部规格暂无报价",
                "顾客打开价目页面",
                "无报价条目自动隐藏，全部无报价时展示友好提示与联系入口",
                "boundary",
            ),
        ],
    },
    {
        "code": "REQ-GEN-MERCHANT-CARD",
        "name": "商户信息与一键联系展示",
        "aliases": ["商户信息", "联系我们", "门店名片", "一键拨号", "页尾联系方式"],
        "module": "通用/内容/展示",
        "statement": (
            "展示商户名称、门店地址、营业时间与联系电话，支持在移动端一键拨打电话或复制联系方式，"
            "基础资料由客户上线前一次性提供。"
        ),
        "terminals": ["客户 H5", "H5", "微信小程序", "原生 App"],
        "roles": ["访客", "查看信息的顾客"],
        "rules": [
            "展示商户名称、地址、营业时间及联系电话，具体信息由客户上线前提供",
            "点击电话号码支持唤起系统拨号或一键复制到剪贴板",
            "商户信息变更时通过更新配置并重新发布生效",
        ],
        "exclusions": ["不包含在线客服即时聊天", "不包含多门店LBS导航定位"],
        "estimate": {"product": 0.5, "design": 0.5, "frontend": 1.5, "backend": 0.0, "test": 0.5},
        "acceptance": [
            (
                "完整展示商户联系信息",
                "已配置商户名称、地址、营业时间与联系电话",
                "访客浏览页面商户信息区",
                "各项资料完整准确展示，无截断错位",
                "main",
            ),
            (
                "一键拨号或复制可用",
                "访客在手机端浏览商户信息",
                "点击联系电话或复制按钮",
                "正常唤起系统拨号界面或成功复制号码并给出提示",
                "main",
            ),
        ],
    },
    {
        "code": "REQ-GEN-H5-SHARE",
        "name": "H5 微信分享卡片配置",
        "aliases": ["微信分享卡片", "H5分享", "转发卡片", "朋友圈分享卡片"],
        "module": "通用/内容/互动",
        "statement": (
            "为 H5 页面配置在微信内转发好友或分享朋友圈时的固定标题、缩略图与摘要文案，"
            "素材由客户上线前提供，保证转发展示美观规范。"
        ),
        "terminals": ["客户 H5", "H5"],
        "roles": ["访客", "分享页面的用户"],
        "rules": [
            "分享标题、缩略图与摘要文案由客户上线前提供并固定配置",
            "微信内打开并转发时展示标准图文卡片，非微信浏览器正常保留链接分享",
            "素材变更通过修改静态配置重新发布生效",
        ],
        "exclusions": ["不包含裂变分销追踪", "不包含动态生成个性化海报"],
        "estimate": {"product": 0.5, "design": 0.5, "frontend": 1.5, "backend": 0.5, "test": 0.5},
        "acceptance": [
            (
                "微信转发展示图文卡片",
                "已配置客户提供的分享标题、缩略图与摘要",
                "用户在微信内打开 H5 链接并转发给好友",
                "转发消息展示配置的标题、缩略图与摘要，点击可直达页面",
                "main",
            ),
        ],
    },
]


def _to_create(item: dict) -> AtomCreate:
    return AtomCreate(
        code=item["code"],
        name=item["name"],
        aliases=item.get("aliases", []),
        module_path=item["module"],
        domain="通用",
        statement=item["statement"],
        scope={"terminals": item.get("terminals", []), "roles": item.get("roles", [])},
        rules=item.get("rules", []),
        exclusions=item.get("exclusions", []),
        estimate=item.get("estimate", {}),
        acceptance=[
            {
                "scenario": scenario,
                "given": given,
                "when": when,
                "then": then,
                "category": category,
            }
            for scenario, given, when, then, category in item["acceptance"]
        ],
    )


def seed_static_display() -> dict:
    create_all()
    summary = {"created": 0, "existing": 0, "published": 0, "codes": []}
    with Session(engine) as session:
        tenant = ensure_default_tenant(session)
        bind_tenant(session, tenant.id)
        actor = Actor(
            user_id="generic-seed",
            tenant_id=tenant.id,
            role="admin",
            name="Generic Seed",
        )
        families = family_service.ensure_families(session, actor)
        for item in STATIC_DISPLAY_ATOMS:
            existing = session.exec(
                select(Atom).where(Atom.tenant_id == actor.tenant_id, Atom.code == item["code"])
            ).first()
            if existing:
                summary["existing"] += 1
                continue
            atom = create_atom(session, actor, _to_create(item))
            family = families[family_code_for_module(item["module"])]
            atom.family_id = family.id
            if not atom.tags:
                atom.tags = [
                    family.name,
                    *[str(a) for a in item.get("aliases", []) if len(str(a)) <= 8][:3],
                ]
            session.add(atom)
            session.commit()
            if atom.current_version_id:
                publish_version(session, actor, atom.current_version_id)
                summary["published"] += 1
            summary["created"] += 1
            summary["codes"].append(item["code"])
    return summary


def main() -> None:
    print(json.dumps(seed_static_display(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
