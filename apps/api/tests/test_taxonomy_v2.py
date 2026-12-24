from app.extract.taxonomy_v2 import _industries, _mapping, _requirement_type


def _row(statement: str, category: str = "登录", module: str = "账号 / 登录") -> dict:
    return {
        "族ID": "fam_x",
        "族名称": "登录",
        "分类": category,
        "代表陈述": statement,
        "模块路径": module,
    }


def test_login_maps_to_identity_capability() -> None:
    result = _mapping(_row("用户在小程序微信登录"))
    assert result["v2业务域"] == "账号与权限"
    assert result["v2能力域"] == "登录注册"
    assert result["v2能力子域"] == "登录"


def test_payment_method_maps_to_payment_capability() -> None:
    result = _mapping(
        _row("用户在小程序通过微信、支付宝支付", category="支付", module="支付 / 收款")
    )
    assert result["v2业务域"] == "支付与结算"
    assert result["v2能力域"] == "支付"
    assert result["v2能力子域"] == "支付方式"


def test_order_view_maps_to_order_capability() -> None:
    result = _mapping(_row("用户在小程序查看订单", category="订单", module="订单 / 订单列表"))
    assert result["v2业务域"] == "商品与交易"
    assert result["v2能力域"] == "订单管理"
    assert result["v2能力子域"] == "订单查询"


def test_industry_tags_are_multi_label_with_primary() -> None:
    tags = _industries("医院患者挂号，同时支持酒店预订")
    assert tags[0] == "医疗健康"
    assert "旅游酒店" in tags


def test_requirement_type_detects_rules_and_nfr() -> None:
    assert _requirement_type("订单金额不得超过授信额度") == "业务规则"
    assert _requirement_type("系统需支持 1000 并发，响应时间小于 2 秒") == "非功能"
    assert _requirement_type("用户在小程序查看订单") == "功能"
