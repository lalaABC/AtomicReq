def _atom(code, name, statement, module="电商/订单", acceptance=None):
    return {
        "code": code,
        "name": name,
        "statement": statement,
        "module_path": module,
        "scope": {"terminals": ["小程序"], "roles": ["用户"]},
        "rules": ["测试规则"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 1, "test": 1},
        "acceptance": acceptance
        or [{"scenario": f"{name}主流程", "given": "前置", "when": "操作", "then": "成功"}],
    }


def _publish(client, payload):
    created = client.post("/api/v1/atoms", json=payload).json()
    client.post(f"/api/v1/atoms/versions/{created['current_version']['id']}/publish")
    return created


def test_search_ranks_name_match_first(client):
    _publish(client, _atom("REQ-REFUND", "订单退款", "买家可申请退款"))
    _publish(client, _atom("REQ-COUPON", "优惠券", "结算时抵扣"))
    _publish(client, _atom("REQ-APPROVAL", "审批流", "多级审批"))

    response = client.get("/api/v1/atoms/search", params={"q": "退款"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert body["items"][0]["code"] == "REQ-REFUND"
    assert "退款" in body["items"][0]["matched_terms"]


def test_search_excludes_drafts_by_default(client):
    payload = _atom("REQ-DRAFT", "草稿需求", "尚未发布的退款需求")
    created = client.post("/api/v1/atoms", json=payload).json()

    response = client.get("/api/v1/atoms/search", params={"q": "退款"})
    assert response.json()["total"] == 0

    response = client.get("/api/v1/atoms/search", params={"q": "退款", "include_drafts": True})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["atom_id"] == created["id"]


def test_search_empty_query_returns_no_unrelated_rows(client):
    _publish(client, _atom("REQ-REFUND", "订单退款", "买家可申请退款"))
    response = client.get("/api/v1/atoms/search", params={"q": "区块链"})
    assert response.json()["total"] == 0


def test_single_character_tokens_do_not_pollute_results(client):
    _publish(client, _atom("REQ-I18N", "多语言配置", "支持配置多种语言"))
    _publish(client, _atom("REQ-GOODS", "商品管理", "商品名称最多60字"))
    response = client.get("/api/v1/atoms/search", params={"q": "多语言"})
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["code"] == "REQ-I18N"


def test_multi_token_query_requires_more_than_one_weak_match(client):
    _publish(client, _atom("REQ-PAY-WECHAT", "微信支付", "用户选择微信支付完成付款"))
    _publish(client, _atom("REQ-AUTH-WECHAT", "微信授权登录", "通过微信授权登录"))
    response = client.get("/api/v1/atoms/search", params={"q": "微信支付"})
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["code"] == "REQ-PAY-WECHAT"
