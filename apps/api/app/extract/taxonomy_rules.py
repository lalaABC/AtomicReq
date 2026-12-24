"""Classification rules for atom families: bucket decisions and labels."""

from __future__ import annotations

import re

BASE_CATEGORIES = {
    "登录",
    "账号",
    "权限",
    "客户",
    "会员",
    "支付",
    "结算",
    "订单",
    "商品",
    "购物车",
    "库存",
    "采购",
    "履约",
    "预约",
    "内容",
    "消息",
    "审批",
    "数据",
    "系统",
    "地址",
    "搜索",
    "门店",
    "退款",
}

STATUS = {
    "foundation": "基石",
    "general": "通用",
    "review": "复核",
    "rejected": "淘汰",
}

_UNCLASSIFIED_BAD = re.compile(
    r"泛需求|xbb|xaa|SM\d|banner|客控|三维引擎|请求连接|前端|后台3-5|"
    r"详细$|历史$|联系客服客服|关于我们联系|桌面端|手机微信端"
)


def _actions(text: str) -> set[str]:
    return set(text.split())


_ACTION_ALLOWED: dict[str, set[str]] = {
    "登录": _actions("登录 注册 注销 认证 绑定 修改 重置 查看 授权 管理 选择 填写 提交 配置"),
    "账号": _actions(
        "查看 新增 修改 删除 绑定 重置 上传 导出 管理 选择 填写 提交 配置 分配 "
        "充值 注册 注销 登录 授权"
    ),
    "权限": _actions("查看 新增 修改 删除 分配 管理 配置 导出"),
    "客户": _actions("查看 新增 修改 删除 分配 导出 导入 管理 选择 填写 提交 审批"),
    "会员": _actions("查看 新增 修改 删除 充值 购买 注册 申请 审批 分享 管理 导出 选择 配置"),
    "支付": _actions("支付 退款 查看 管理 配置 导出 统计 取消 审批"),
    "结算": _actions("结算 提现 查看 管理 配置 统计 导出 对账 审批 开票"),
    "订单": _actions(
        "查看 新增 修改 删除 取消 支付 退款 发货 收货 导出 打印 管理 审批 "
        "记录 标记 分配 选择 提交 下单 填写 评价 分享"
    ),
    "商品": _actions(
        "查看 新增 修改 删除 导入 导出 管理 选择 配置 上传 购买 下单 分享 收藏 评价 审批"
    ),
    "购物车": _actions("查看 加入 修改 删除 选择 结算 下单 提交"),
    "库存": _actions("查看 新增 修改 删除 盘点 管理 导入 导出"),
    "采购": _actions("查看 新增 修改 删除 审批 管理 导出 导入"),
    "履约": _actions("查看 发货 收货 配送 核销 管理 导出 记录 分配 同步 选择"),
    "预约": _actions("预约 查看 取消 修改 新增 删除 管理 选择 填写 提交 支付 配置"),
    "内容": _actions("查看 新增 修改 删除 管理 评价 收藏 分享 上传 审批 导出"),
    "消息": _actions("查看 通知 管理 配置 删除 标记"),
    "审批": _actions("审批 申请 查看 管理 提交 配置"),
    "数据": _actions("查看 导出 统计 管理 配置"),
    "系统": _actions("配置 查看 修改 管理 新增 删除 导出"),
    "地址": _actions("查看 新增 修改 删除 选择 管理 填写"),
    "搜索": _actions("查看 选择 填写"),
    "门店": _actions("查看 新增 修改 删除 管理 选择 配置 申请 分享"),
    "退款": _actions("退款 查看 申请 审批 管理 修改"),
    "首页": _actions("查看 配置 管理 选择"),
    "企业": _actions("查看 新增 修改 删除 管理 审批 通知 提交 配置"),
    "人力": _actions("查看 新增 修改 删除 管理 审批 统计 导出"),
    "教育": _actions("查看 新增 修改 删除 管理 预约 审批"),
    "医疗": _actions("查看 新增 修改 删除 管理 预约 审批"),
    "集成": _actions("同步 配置 查看 管理 导出 导入"),
}


def _reasons(row: dict[str, str]) -> set[str]:
    return {part for part in (row.get("复核原因") or "").split("、") if part}


def classify_row(row: dict[str, str]) -> tuple[str, str]:
    category = row.get("分类", "")
    status = row.get("复核状态", "")
    reasons = _reasons(row)
    members = int(row.get("成员数") or 0)
    clean = "statement_unclean" not in reasons and "module_unclean" not in reasons
    curated = status == "curated_seed"
    ready = status in {"gold", "curated_seed", "ready_for_review"}

    if category == "未分类" or category.startswith("未分类/"):
        if curated:
            return "review", "unclassified_curated"
        text = f"{row.get('代表陈述', '')} {row.get('族名称', '')}"
        if members <= 1 or _UNCLASSIFIED_BAD.search(text):
            return "rejected", "unclassified_fragment"
        return "review", "unclassified_multi"
    if not clean and members == 1 and not curated:
        return "rejected", "unclean_singleton"
    action = row.get("动作", "")
    if category in BASE_CATEGORIES:
        allowed = _ACTION_ALLOWED.get(category)
        if allowed and action not in allowed:
            return "review", "action_category_mismatch"
        if ready or (members >= 2 and clean):
            return "foundation", "core"
        return "review", "core_needs_review"
    if ready or (members >= 2 and clean):
        return "general", "noncore"
    return "review", "noncore_needs_review"
