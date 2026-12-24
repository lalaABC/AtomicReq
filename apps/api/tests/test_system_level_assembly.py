from __future__ import annotations

from app.services import ai_requirement_service


def test_system_level_hierarchical_assembly_creates_full_feature_tree_and_advances_stage(
    client, monkeypatch
):
    project_resp = client.post(
        "/api/v1/projects",
        json={
            "code": "SYS-TREE-001",
            "name": "全国门店订货与库存协同平台",
            "industry": "零售电商",
            "endpoints": ["PC Web 管理后台", "微信小程序", "数据大屏"],
            "tech_stack": ["Java (Spring Boot)", "Uni-app", "Vue 3"],
            "stage": "lead",
        },
    )
    assert project_resp.status_code == 200, project_resp.text
    project_id = project_resp.json()["id"]

    captured_payload: dict = {}

    def fake_invoke_agent(payload: dict) -> dict:
        captured_payload.update(payload)
        result = {
            "ok": True,
            "model": "mock/system-architect",
            "data": {
                "reply": "已为您拼装完整的三层系统功能清单，覆盖 3 大核心模块共 8 项功能。",
                "questions": ["门店订货是否需要支持总部先审后发？"],
                "matched_solution_codes": [],
                "matched_module_codes": [],
                "system_features": [
                    {
                        "module_l1": "用户与权限中心",
                        "module_l2": "账号认证",
                        "name": "手机号验证码登录",
                        "origin": "greenfield",
                        "priority": "P0",
                        "description": "支持门店员工与管理员手机号一键登录",
                        "estimate": {
                            "product": 2,
                            "design": 2,
                            "frontend": 4,
                            "backend": 4,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "用户与权限中心",
                        "module_l2": "组织权限",
                        "name": "多角色与门店数据隔离",
                        "origin": "greenfield",
                        "priority": "P0",
                        "description": "按区域/门店维度隔离订单与库存数据",
                        "estimate": {
                            "product": 2,
                            "design": 2,
                            "frontend": 4,
                            "backend": 6,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "门店订货与库存协同",
                        "module_l2": "商品与目录",
                        "name": "门店可订商品目录管理",
                        "origin": "greenfield",
                        "priority": "P0",
                        "description": "维护SKU、价格策略与起订量",
                        "estimate": {
                            "product": 2,
                            "design": 3,
                            "frontend": 6,
                            "backend": 6,
                            "test": 3,
                        },
                    },
                    {
                        "module_l1": "门店订货与库存协同",
                        "module_l2": "下单履约",
                        "name": "门店小程序报货下单",
                        "origin": "greenfield",
                        "priority": "P0",
                        "description": "门店端快速加购并提交订货单",
                        "estimate": {
                            "product": 3,
                            "design": 4,
                            "frontend": 8,
                            "backend": 8,
                            "test": 3,
                        },
                    },
                    {
                        "module_l1": "门店订货与库存协同",
                        "module_l2": "库存管理",
                        "name": "库存预警与补货提醒",
                        "origin": "greenfield",
                        "priority": "P1",
                        "description": "低于安全库存自动推送补货提醒",
                        "estimate": {
                            "product": 2,
                            "design": 2,
                            "frontend": 4,
                            "backend": 6,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "经营看板与财务对账",
                        "module_l2": "经营大屏",
                        "name": "总部实时履约监控大屏",
                        "origin": "greenfield",
                        "priority": "P1",
                        "description": "实时展示各区域门店订货与履约率",
                        "estimate": {
                            "product": 2,
                            "design": 4,
                            "frontend": 8,
                            "backend": 4,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "经营看板与财务对账",
                        "module_l2": "对账结算",
                        "name": "门店月度对账单导出",
                        "origin": "greenfield",
                        "priority": "P1",
                        "description": "按门店汇总周期货款并支持Excel导出",
                        "estimate": {
                            "product": 2,
                            "design": 1,
                            "frontend": 4,
                            "backend": 5,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "经营看板与财务对账",
                        "module_l2": "消息通知",
                        "name": "订单状态变更微信通知",
                        "origin": "greenfield",
                        "priority": "P2",
                        "description": "审核通过、发货、签收自动推送模板消息",
                        "estimate": {
                            "product": 1,
                            "design": 1,
                            "frontend": 2,
                            "backend": 4,
                            "test": 1,
                        },
                    },
                ],
                "intents": [],
            },
        }
        # 新硬规则要求每个新增功能补齐使用端、角色、分层、页面与验收标准
        for feat in result["data"]["system_features"]:
            feat["terminal"] = "PC Web 管理后台"
            feat["role"] = "门店店长"
            feat["layer"] = "frontend"
            feat["page"] = f"{feat['name']}页"
            feat["acceptance"] = [f"{feat['name']}保存后立即生效"]
        return result

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", fake_invoke_agent)

    chat_resp = client.post(
        "/api/v1/agent/chat",
        json={
            "project_id": project_id,
            "message": "搭建全国门店订货与库存协同平台，包含PC后台、小程序和经营大屏",
        },
    )
    assert chat_resp.status_code == 200, chat_resp.text
    body = chat_resp.json()

    # Verify full project context + asset catalog were passed to the LLM
    assert captured_payload["project"]["industry"] == "零售电商"
    assert "数据大屏" in captured_payload["project"]["endpoints"]
    assert "Vue 3" in captured_payload["project"]["tech_stack"]
    assert "catalog" in captured_payload

    # Verify ALL 8 hierarchical candidates were created (zero [:3] truncation!)
    # 无冲突新增候选自动入表，项目阶段自动推进到 scoping
    candidates = body["candidates"]
    assert len(candidates) == 8
    l1_modules = {c["module_l1"] for c in candidates}
    assert l1_modules == {"用户与权限中心", "门店订货与库存协同", "经营看板与财务对账"}
    assert body["auto_applied_count"] == 8
    assert body["run"]["status"] == "approved"
    assert all(c["status"] == "approved" for c in candidates)
    assert all(c["estimate_total"] > 0 for c in candidates)

    detail_resp = client.get(f"/api/v1/projects/{project_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["stage"] == "scoping"
    assert detail["included_count"] == 8
    assert detail["total_hours"] == sum(c["estimate_total"] for c in candidates)
    login_req = next(r for r in detail["requirements"] if r["name"] == "手机号验证码登录")
    assert login_req["custom_module_path"] == "用户与权限中心 / 账号认证"
