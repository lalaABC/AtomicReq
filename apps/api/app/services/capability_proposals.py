"""能力模板搜索与基于规则的动作/对象提案生成。

从 capability_service 拆出（行数与职责治理）：搜索打分的入口和绑定提案规则。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlmodel import Session, col, select

from app.models import Atom, AtomCapabilityBinding, CapabilityTemplate
from app.services.capability_matching import _normalize_action, score_template


def search_capabilities(
    session: Session,
    tenant_id: str,
    *,
    module: str | None = None,
    action: str | None = None,
    object_value: str | None = None,
    terminal: str | None = None,
    role: str | None = None,
    config: dict[str, Any] | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    normalized_action = _normalize_action(action)
    templates = session.exec(
        select(CapabilityTemplate).where(
            CapabilityTemplate.tenant_id == tenant_id,
            CapabilityTemplate.status == "active",
        )
    ).all()
    config = config or {}
    results = [
        scored
        for template in templates
        if (
            scored := score_template(
                template, normalized_action, object_value, module, role, terminal, config
            )
        )
        is not None
    ]
    results.sort(key=lambda item: (-item["score"], item["name"]))
    return results[:limit]


ACTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("change_status", re.compile(r"上下架|启用|禁用|冻结|解冻|状态变更|变更状态|设为")),
    ("export", re.compile(r"导出|下载|生成\s*Excel", re.I)),
    ("import", re.compile(r"导入|批量导入")),
    ("delete", re.compile(r"删除|移除|清理")),
    ("create", re.compile(r"新增|创建|添加|新建")),
    ("approve", re.compile(r"审批|审核|会签")),
    ("notify", re.compile(r"通知|推送|提醒|发消息")),
    ("sync", re.compile(r"同步|对接|回调|集成")),
    ("pay", re.compile(r"支付|付款|充值")),
    ("refund", re.compile(r"退款|退单")),
    ("view_detail", re.compile(r"详情|详情页")),
    ("view_list", re.compile(r"列表|列表页")),
    ("edit", re.compile(r"修改|编辑|更新|维护")),
    ("view_list", re.compile(r"查看")),
)


def _action_for_text(text: str) -> str:
    for action, pattern in ACTION_PATTERNS:
        if pattern.search(text):
            return action
    return ""


OBJECT_TERMS: tuple[str, ...] = (
    "购物车",
    "优惠券",
    "发票",
    "结算",
    "报表",
    "库存",
    "仓库",
    "采购",
    "供应商",
    "品牌",
    "分类",
    "标签",
    "评论",
    "收藏",
    "地址",
    "门店",
    "员工",
    "用户",
    "角色",
    "权限",
    "课程",
    "患者",
    "床位",
    "车辆",
    "设备",
    "商品",
    "订单",
    "客户",
    "会员",
    "消息",
    "文件",
    "数据",
    "内容",
    "帖子",
    "动态",
    "广告",
    "活动",
    "预约",
    "工单",
    "任务",
    "招聘",
    "考勤",
    "工资",
    "合同",
    "房源",
    "酒店",
    "房间",
    "景点",
    "门票",
    "物流",
    "包裹",
    "司机",
    "骑手",
    "师傅",
    "技师",
    "医生",
    "学生",
    "教师",
    "家长",
    "宠物",
    "退款",
    "余额",
    "单号",
    "礼品卡",
    "轨迹",
    "考题",
    "试题",
    "缴费",
    "班级",
    "报名",
    "提现",
    "开票",
    "轮播图",
    "图片",
    "照片",
    "视频",
    "成绩",
    "主播",
    "佣金",
    "分成",
    "预定",
    "预订",
    "场地",
    "考试",
    "协议",
)


def _object_for_text(text: str) -> str:
    for obj in OBJECT_TERMS:
        if obj in text:
            return obj
    return ""


def propose_bindings_for_atoms(
    session: Session, tenant_id: str, *, commit: bool = True
) -> dict[str, Any]:
    templates = {
        row.action_key: row
        for row in session.exec(
            select(CapabilityTemplate).where(
                CapabilityTemplate.tenant_id == tenant_id,
                CapabilityTemplate.status == "active",
            )
        ).all()
    }
    atoms = session.exec(
        select(Atom).where(
            Atom.tenant_id == tenant_id,
            col(Atom.code).like("REQ-V2-%"),
        )
    ).all()
    stats: Counter[str] = Counter()
    by_template: Counter[str] = Counter()
    for atom in atoms:
        text = " ".join([atom.name, *[str(alias) for alias in (atom.aliases or [])]])
        action = _action_for_text(text)
        obj = _object_for_text(text)
        if not action or not obj or action not in templates:
            stats["unbound"] += 1
            continue
        template = templates[action]
        existing = session.exec(
            select(AtomCapabilityBinding).where(
                AtomCapabilityBinding.atom_id == atom.id,
                AtomCapabilityBinding.template_id == template.id,
                AtomCapabilityBinding.object_type == obj,
            )
        ).first()
        if existing is not None:
            stats["existing"] += 1
            continue
        has_primary = session.exec(
            select(AtomCapabilityBinding).where(
                AtomCapabilityBinding.atom_id == atom.id,
                col(AtomCapabilityBinding.is_primary).is_(True),
                AtomCapabilityBinding.status != "rejected",
            )
        ).first()
        confidence = 0.9 if atom.name.startswith(("导出", "查看", "修改", "编辑")) else 0.7
        session.add(
            AtomCapabilityBinding(
                tenant_id=tenant_id,
                atom_id=atom.id,
                template_id=template.id,
                template_version_id=template.current_version_id,
                object_type=obj,
                object_label=obj,
                slot_values={},
                is_primary=has_primary is None,
                confidence=confidence,
                source="rule",
                status="proposed",
                review_status="pending",
            )
        )
        stats["proposed"] += 1
        by_template[template.code] += 1
    if commit:
        session.commit()
    return {
        "atoms": len(atoms),
        "proposed": stats["proposed"],
        "existing": stats["existing"],
        "unbound": stats["unbound"],
        "by_template": dict(by_template),
    }
