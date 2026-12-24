from app.extract.family_rules import (
    _category,
    _compose_statement,
    _family_key,
    _statement_clean,
    _variant_statement,
    _variant_values,
)


def _row(statement: str, module: str, role: str = "用户", terminal: str = "小程序") -> dict:
    return {
        "规范ID": "x",
        "业务域": "其他",
        "原子陈述": statement,
        "模块路径": module,
        "角色": role,
        "终端": terminal,
        "变体值": "",
        "质量分": "0.75",
        "证据数": "2",
    }


def test_category_and_family_domain_are_normalized() -> None:
    assert _category("账号 / 登录 / 微信") == "登录"
    assert _family_key(_row("用户在APP微信登录", "CRM / 登录"))[:2] == ("账号", "登录")


def test_login_variants_are_aggregated_without_payment_noise() -> None:
    rows = [
        _row("用户在小程序微信登录", "账号 / 登录"),
        _row("用户在小程序手机号验证码登录", "账号 / 登录"),
        _row("用户在小程序账号密码登录", "账号 / 登录"),
    ]
    variants = _variant_values(rows, "登录", "登录")
    assert "微信" in variants["登录方式"]
    assert "手机号" in variants["登录方式"]
    assert "账号密码" in variants["登录方式"]
    assert "支付方式" not in variants
    statement = _variant_statement("用户", "小程序", "登录", "登录", variants)
    assert "登录" in statement
    assert "微信" in statement


def test_order_view_uses_order_status_variants_not_payment_methods() -> None:
    rows = [
        _row("用户在小程序查看待付款订单", "订单 / 订单列表"),
        _row("用户在小程序查看待发货订单", "订单 / 订单列表"),
        _row("用户在小程序查看已完成订单", "订单 / 订单列表"),
    ]
    variants = _variant_values(rows, "订单", "查看")
    statement = _variant_statement("用户", "小程序", "查看", "订单", variants)
    assert "订单" in statement
    assert "待付款" in statement
    assert "支付" not in statement


def test_statement_clean_rejects_technical_fragments() -> None:
    assert _statement_clean("用户在小程序查看订单") is True
    assert _statement_clean("管理员在PC后台查看++GB28181InfoList object") is False
    assert _statement_clean("用户开户账户只读:是否默认只读") is False


def test_compose_statement_special_cases() -> None:
    assert _compose_statement("用户", "小程序", "查看", "登录") == "用户在小程序查看登录记录"
    assert _compose_statement("管理员", "PC后台", "查看", "数据") == "管理员在PC后台查看数据统计"
