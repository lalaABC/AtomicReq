from app.extract.import_plan import _atom_name, _complexity, _match


def test_atom_name_strips_role_and_terminal() -> None:
    assert _atom_name("用户在小程序查看订单", "用户", "小程序", "x") == "查看订单"
    assert _atom_name("管理员在PC后台审批退款", "管理员", "PC后台", "x") == "审批退款"


def test_complexity_from_estimate() -> None:
    assert _complexity({"backend": 8, "test": 4}) == "simple"
    assert _complexity({"backend": 20, "test": 10}) == "medium"
    assert _complexity({"backend": 40, "test": 20}) == "complex"


def test_match_existing_atom_by_name() -> None:
    existing = [
        {
            "code": "REQ-OLD",
            "name": "查看订单",
            "statement": "用户查看订单",
            "name_norm": "查看订单",
            "statement_norm": "用户查看订单",
        }
    ]
    code, score = _match("查看订单", "用户在小程序查看订单", existing)
    assert code == "REQ-OLD"
    assert score == 1.0
