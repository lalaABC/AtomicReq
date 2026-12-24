from app.extract.curate import _clean_module, _clean_statement, _name


def test_clean_statement_removes_duplicate_words() -> None:
    assert (
        _clean_statement("管理员在PC后台后台设置小程序小程序轮播图")
        == "管理员在PC后台设置小程序轮播图"
    )


def test_clean_module_limits_depth() -> None:
    assert _clean_module(" 账号 / 注册登录 / 微信 / 授权 ") == "账号 / 注册登录 / 微信"


def test_atom_name_strips_role_and_terminal() -> None:
    assert _name("用户在小程序使用微信注册", "用户") == "使用微信注册"
    assert _name("管理员在PC后台审核订单", "管理员") == "审核订单"
