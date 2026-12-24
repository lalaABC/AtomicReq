"""冷启动种子数据：生鲜冷链标准功能清单。"""

from __future__ import annotations

from typing import Any

SEED_ATOMS_COLD_CHAIN: list[dict[str, Any]] = [
    # --- 生鲜冷链 B2B 订货与温控 ---
    {
        "code": "REQ-COLD-TIER",
        "name": "B2B 客户分级与账期授信下单",
        "domain": "生鲜冷链",
        "module_path": "冷链订货与温控/B2B 批量订货",
        "statement": (
            "支持按门店等级配置专属商品目录与起订量，支持周结/月结账期授信额度校验与超额拦截。"
        ),
        "terminals": ["客户订货小程序", "调度管理后台"],
        "roles": ["采购员", "商务经理"],
        "estimate": {"product": 6, "design": 4, "frontend": 10, "backend": 16, "test": 8},
        "acceptance": [
            {
                "scenario": "授信额度充足放行与超额拦截",
                "given": "B2B 客户已开通月结授信额度",
                "when": "采购员提交超出剩余授信额度的批量订单",
                "then": "系统阻断下单并提示发起临时授信特批",
                "category": "boundary",
            }
        ],
    },
    {
        "code": "REQ-COLD-CART",
        "name": "多温层冷链购物车拆单",
        "domain": "生鲜冷链",
        "module_path": "冷链订货与温控/B2B 批量订货",
        "statement": (
            "购物车自动识别冷冻、冷藏、常温三温层商品属性，按温区拆分子履约单并校验起送件数。"
        ),
        "terminals": ["客户订货小程序"],
        "roles": ["采购员"],
        "estimate": {"product": 4, "design": 4, "frontend": 10, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "混选多温层商品自动拆单",
                "given": "购物车同时包含冷冻肉类与冷藏蔬果",
                "when": "采购员点击提交订单",
                "then": "系统自动拆分为冷冻与冷藏两条履约子单",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-COLD-CUTOFF",
        "name": "截单时间窗与顺延排期",
        "domain": "生鲜冷链",
        "module_path": "冷链订货与温控/B2B 批量订货",
        "statement": (
            "按配送线路配置每日截单时间点，超时下单自动顺延至次日配送波次并在下单页明确提示。"
        ),
        "terminals": ["客户订货小程序", "调度管理后台"],
        "roles": ["采购员", "调度员"],
        "estimate": {"product": 3, "design": 2, "frontend": 6, "backend": 8, "test": 4},
        "acceptance": [
            {
                "scenario": "超过每日截单点自动顺延波次",
                "given": "华东线路截单时间为每日 22:00",
                "when": "客户在 22:15 提交订单",
                "then": "配送日期自动顺延至后日早班波次",
                "category": "boundary",
            }
        ],
    },
    {
        "code": "REQ-COLD-TEMP",
        "name": "车厢温湿度实时监控与告警",
        "domain": "生鲜冷链",
        "module_path": "冷链订货与温控/温控履约",
        "statement": "接入冷链车载传感器上报温湿度曲线，支持各温区阈值配置及超温即时预警推送。",
        "terminals": ["司机端小程序", "调度管理后台"],
        "roles": ["司机", "调度员"],
        "estimate": {"product": 6, "design": 4, "frontend": 12, "backend": 18, "test": 8},
        "acceptance": [
            {
                "scenario": "车厢超温触发实时告警",
                "given": "冷冻区温度上限设为 -15℃",
                "when": "设备连续 3 分钟上报 -10℃",
                "then": "调度后台与司机端同步弹出超温告警并留痕",
                "category": "exception",
            }
        ],
    },
    {
        "code": "REQ-COLD-WEIGH",
        "name": "签收实重核销与损耗登记",
        "domain": "生鲜冷链",
        "module_path": "冷链订货与温控/温控履约",
        "statement": "支持生鲜非标品按实称重量回填签收单，自动计算途损比例并支持拍照留证。",
        "terminals": ["司机端小程序", "调度管理后台"],
        "roles": ["司机", "收货员"],
        "estimate": {"product": 4, "design": 4, "frontend": 8, "backend": 10, "test": 6},
        "acceptance": [
            {
                "scenario": "实称重量差异登记与拍照留证",
                "given": "配送单包含非标称重生鲜品",
                "when": "司机录入实收重量并上传磅单照片",
                "then": "系统自动计算差异率并生成损耗确认单",
                "category": "main",
            }
        ],
    },
    # --- 生鲜冷链排线与仓配调度 ---
    {
        "code": "REQ-COLD-WAVE",
        "name": "波次拣货与冷库库位管理",
        "domain": "生鲜冷链",
        "module_path": "冷链仓配调度/仓配分拣",
        "statement": "按配送波次汇总客户订单生成分拣任务单，支持按温区库位扫码拣货与复核装筐。",
        "terminals": ["调度管理后台"],
        "roles": ["仓管员", "分拣员"],
        "estimate": {"product": 6, "design": 4, "frontend": 10, "backend": 14, "test": 6},
        "acceptance": [
            {
                "scenario": "按波次生成分拣单并扫码复核",
                "given": "早班波次存在多笔待拣货订单",
                "when": "仓管员一键合波并完成扫码复核",
                "then": "库存扣减且订单状态流转至待装车",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-COLD-BATCH",
        "name": "批次效期管理与溯源码追踪",
        "domain": "生鲜冷链",
        "module_path": "冷链仓配调度/仓配分拣",
        "statement": (
            "记录入库生产批次与保质期，拣货默认先进先出（FIFO），生成一物一码冷链溯源标签。"
        ),
        "terminals": ["调度管理后台", "客户订货小程序"],
        "roles": ["仓管员", "质检员"],
        "estimate": {"product": 4, "design": 2, "frontend": 8, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "临期预警与先进先出推荐",
                "given": "同一商品存在两个不同生产批次",
                "when": "生成分拣任务",
                "then": "系统优先分配临近效期批次并标记临期提醒",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-COLD-ROUTE",
        "name": "多温区车辆排线与发车调度",
        "domain": "生鲜冷链",
        "module_path": "冷链仓配调度/智能排线",
        "statement": "结合门店地理坐标、车辆载重与温区容量生成配送排线方案，支持调度员拖拽微调。",
        "terminals": ["调度管理后台"],
        "roles": ["调度员"],
        "estimate": {"product": 6, "design": 6, "frontend": 14, "backend": 16, "test": 8},
        "acceptance": [
            {
                "scenario": "按区域与载重生成排线任务",
                "given": "当日待配送门店坐标与可用冷藏车已维护",
                "when": "调度员点击智能排线并发布发车单",
                "then": "司机端即时收到排线顺序与导航地址列表",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-COLD-SIGN",
        "name": "司机端送达拍照与电子签收",
        "domain": "生鲜冷链",
        "module_path": "冷链仓配调度/智能排线",
        "statement": (
            "司机到达门店后拍照上传签收单并采集收货人手写电子签名，异常件支持现场拒收登记。"
        ),
        "terminals": ["司机端小程序"],
        "roles": ["司机", "收货员"],
        "estimate": {"product": 3, "design": 4, "frontend": 8, "backend": 8, "test": 4},
        "acceptance": [
            {
                "scenario": "门店电子签收并回传签收凭证",
                "given": "司机已到达指定门店",
                "when": "上传现场照片并提交收货人签名",
                "then": "订单标记为已签收，调度后台实时可见签收单",
                "category": "main",
            }
        ],
    },
]
