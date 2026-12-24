"""冷启动种子数据：B2C 零售电商标准功能清单。"""

from __future__ import annotations

from typing import Any

SEED_ATOMS_RETAIL: list[dict[str, Any]] = [
    # --- B2C 电商前台交易 ---
    {
        "code": "REQ-EC-GOODS",
        "name": "商品列表与详情展示",
        "domain": "零售电商",
        "module_path": "电商前台交易/商品与购物车",
        "statement": (
            "支持按分类、关键词与销量排序浏览商品列表，查看"
            "多规格 SKU 详情、图文说明与实时库存状态。"
        ),
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "运营"],
        "estimate": {"product": 4, "design": 6, "frontend": 12, "backend": 10, "test": 6},
        "acceptance": [
            {
                "scenario": "按类目筛选与查看 SKU 详情",
                "given": "后台已上架多规格商品并维护库存",
                "when": "买家在小程序按类目筛选并切换规格",
                "then": "页面展示对应规格图片、库存余量及可购状态",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-CART",
        "name": "标准购物车管理",
        "domain": "零售电商",
        "module_path": "电商前台交易/商品与购物车",
        "statement": "支持多规格商品加购、数量增减、批量勾选结算及失效商品自动置灰提醒。",
        "terminals": ["微信小程序"],
        "roles": ["买家"],
        "estimate": {"product": 3, "design": 4, "frontend": 10, "backend": 8, "test": 4},
        "acceptance": [
            {
                "scenario": "购物车加购与勾选汇总",
                "given": "买家已登录小程序",
                "when": "将多个商品加入购物车并调整数量",
                "then": "购物车持久化保存并实时校验库存上限",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-COUPON",
        "name": "优惠券领用与核销",
        "domain": "零售电商",
        "module_path": "电商前台交易/商品与购物车",
        "statement": "运营可配置满减券与折扣券发放规则，买家领券后在结算页自动匹配可用券并核销。",
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "运营"],
        "estimate": {"product": 4, "design": 4, "frontend": 8, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "结算页自动匹配可用券",
                "given": "买家账户内有未过期且满足门槛的优惠券",
                "when": "进入订单确认页选择核销",
                "then": "系统校验核销规则并锁定优惠券状态为已使用",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-ORDER",
        "name": "订单创建与状态流转",
        "domain": "零售电商",
        "module_path": "电商前台交易/下单与支付",
        "statement": "支持收货地址选择、锁库存下单、待支付超时自动关单以及发货物流轨迹查询。",
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "客服"],
        "estimate": {"product": 6, "design": 4, "frontend": 12, "backend": 16, "test": 8},
        "acceptance": [
            {
                "scenario": "下单锁库存与超时自动取消",
                "given": "商品库存充足且买家已填写收货地址",
                "when": "提交订单且 30 分钟未支付",
                "then": "系统自动关闭订单并释放占用库存",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-WXPAY",
        "name": "微信支付集成与回调对账",
        "domain": "零售电商",
        "module_path": "电商前台交易/下单与支付",
        "statement": (
            "对接微信 JSAPI 支付下单、异步通知验签与幂等入账，支持支付状态主动轮询兜底。"
        ),
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "财务"],
        "estimate": {"product": 3, "design": 2, "frontend": 6, "backend": 14, "test": 6},
        "acceptance": [
            {
                "scenario": "支付回调幂等更新订单状态",
                "given": "买家完成微信支付",
                "when": "支付网关重复推送成功回调",
                "then": "系统仅处理一次并将订单推进至待发货状态",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-REFUND",
        "name": "订单售后与原路退款",
        "domain": "零售电商",
        "module_path": "电商前台交易/下单与支付",
        "statement": (
            "支持未发货整单取消与已发货售后审核，通过后调用原支付渠道原路退回并记录审计日志。"
        ),
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "客服"],
        "estimate": {"product": 4, "design": 2, "frontend": 6, "backend": 10, "test": 6},
        "acceptance": [
            {
                "scenario": "未发货订单申请退款原路退回",
                "given": "订单已支付但尚未发货",
                "when": "买家提交退款申请",
                "then": "系统原路发起退款并回滚库存",
                "category": "main",
            }
        ],
    },
    # --- 会员与营销增长 ---
    {
        "code": "REQ-EC-MEMBER",
        "name": "会员等级与成长值体系",
        "domain": "零售电商",
        "module_path": "会员与营销增长/会员体系",
        "statement": "支持按消费频次与成长值自动升降会员等级，展示会员专属权益与成长明细。",
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "运营"],
        "estimate": {"product": 4, "design": 4, "frontend": 8, "backend": 10, "test": 4},
        "acceptance": [
            {
                "scenario": "订单完成累计成长值并自动升级",
                "given": "普通会员成长值距离银卡仅差 10 分",
                "when": "完成一笔有效订单",
                "then": "成长值入账并自动升级为银卡会员",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-POINTS",
        "name": "会员积分获取与抵扣",
        "domain": "零售电商",
        "module_path": "会员与营销增长/会员体系",
        "statement": (
            "订单确认收货后按规则发放积分，支持积分商城兑换及下单按比例抵扣，退款自动扣回。"
        ),
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "运营"],
        "estimate": {"product": 3, "design": 2, "frontend": 6, "backend": 8, "test": 4},
        "acceptance": [
            {
                "scenario": "积分抵扣与退款回退",
                "given": "会员账户拥有可用积分",
                "when": "下单使用积分抵扣后取消订单",
                "then": "系统按原路径退还已扣积分并写入流水",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-EC-FLASH",
        "name": "限时秒杀与拼团活动",
        "domain": "零售电商",
        "module_path": "会员与营销增长/裂变营销",
        "statement": "支持分时段秒杀专场与好友拼团成团机制，内置限购频控与防超卖库存扣减。",
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["买家", "运营"],
        "estimate": {"product": 6, "design": 6, "frontend": 12, "backend": 16, "test": 8},
        "acceptance": [
            {
                "scenario": "拼团限时未成团自动取消",
                "given": "买家发起 2 人拼团且 24 小时未满员",
                "when": "到达拼团截止时间",
                "then": "系统自动关闭团单并触发原路退款",
                "category": "exception",
            }
        ],
    },
    {
        "code": "REQ-EC-DIST",
        "name": "分销推广与裂变海报",
        "domain": "零售电商",
        "module_path": "会员与营销增长/裂变营销",
        "statement": "支持推广员申请审核、专属小程序码海报生成及订单归因统计报表。",
        "terminals": ["微信小程序", "管理后台"],
        "roles": ["推广员", "运营"],
        "estimate": {"product": 4, "design": 4, "frontend": 10, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "扫码绑定推广归因关系",
                "given": "新用户首次扫描推广员专属海报进入小程序",
                "when": "完成注册并下单",
                "then": "订单正确记录推广归因并在统计看板可见",
                "category": "main",
            }
        ],
    },
]
