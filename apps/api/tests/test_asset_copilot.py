"""资产维护 AI 助手权限门控、真实四库上下文召回与引用校验测试。"""

from __future__ import annotations

from typing import Any

import pytest
from app.services import ai_asset_copilot_service, ai_prompt_store
from fastapi import HTTPException


def test_asset_copilot_permissions_and_summary(client, bd_client) -> None:
    # 普通销售（无管理员或资产维护权限）被拒绝访问
    assert bd_client.get("/api/v1/asset-copilot/summary").status_code == 403
    assert (
        bd_client.post("/api/v1/asset-copilot/chat", json={"message": "盘点资产"}).status_code
        == 403
    )

    # 先创建一条真实行业方案，验证盘点数字来自数据库真实聚合
    create_sol = client.post(
        "/api/v1/industry-solutions",
        json={
            "industry_name": "智慧园区",
            "code": "SOL-PARK-01",
            "name": "园区访客与门禁方案",
            "description": "面向产业园区的通行方案",
            "status": "active",
        },
    )
    assert create_sol.status_code in (200, 201), create_sol.text

    summary_resp = client.get("/api/v1/asset-copilot/summary")
    assert summary_resp.status_code == 200, summary_resp.text
    body = summary_resp.json()
    assert body["summary"]["solution_count"] >= 1
    assert any(item["code"] == "SOL-PARK-01" for item in body["recent_solutions"])


def test_asset_copilot_chat_grounds_context_and_filters_hallucinations(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_resp = client.post(
        "/api/v1/industry-solutions",
        json={
            "industry_name": "物流",
            "code": "SOL-WMS-01",
            "name": "冷链仓储管理方案",
            "status": "active",
        },
    )
    assert create_resp.status_code in (200, 201), create_resp.text

    captured_payload: dict[str, Any] = {}

    def _fake_cli(payload: dict[str, Any]) -> dict[str, Any]:
        captured_payload.update(payload)
        return {
            "ok": True,
            "model": "magpie/auto/glm-5.3-flash",
            "data": {
                "reply": "已检索到冷链仓储管理方案（SOL-WMS-01），可补充温湿度告警规则草案。",
                "references": [
                    {"type": "solution", "code": "SOL-WMS-01", "name": "冷链仓储管理方案"},
                    {"type": "atom", "code": "FAKE-HALLUCINATED-999", "name": "虚构功能"},
                ],
                "draft_seed": "新增冷链温湿度超限自动告警功能，支持阈值配置与消息推送。",
            },
        }

    monkeypatch.setattr(ai_asset_copilot_service, "_invoke_copilot_cli", _fake_cli)

    chat_resp = client.post(
        "/api/v1/asset-copilot/chat",
        json={
            "message": "冷链仓储还缺什么",
            "history": [{"role": "user", "text": "先看看仓储"}],
            "section": "solutions",
            "active_label": "冷链仓储管理方案",
        },
    )
    assert chat_resp.status_code == 200, chat_resp.text
    data = chat_resp.json()
    assert data["ok"] is True
    assert data["model"] == "magpie/auto/glm-5.3-flash"
    assert "SOL-WMS-01" in data["reply"]
    # 虚构编码被服务端过滤，仅保留数据库真实命中的引用
    assert [ref["code"] for ref in data["references"]] == ["SOL-WMS-01"]
    assert data["draft_seed"] and "温湿度" in data["draft_seed"]
    assert captured_payload["section"] == "solutions"
    assert any(item["code"] == "SOL-WMS-01" for item in captured_payload["context_items"])


def test_asset_copilot_prompt_registered_and_error_bubbles(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    ai_prompt_store.ensure_all()
    prompts = ai_prompt_store.list_prompts()
    assert any(item["id"] == "asset-copilot" for item in prompts)

    def _boom(_payload: dict[str, Any]) -> dict[str, Any]:
        raise HTTPException(
            status_code=502,
            detail={"code": "MODEL_UNAVAILABLE", "message": "模型网关暂不可用"},
        )

    monkeypatch.setattr(ai_asset_copilot_service, "_invoke_copilot_cli", _boom)
    resp = client.post("/api/v1/asset-copilot/chat", json={"message": "检查规则缺口"})
    assert resp.status_code == 502
    assert "模型网关暂不可用" in resp.json()["error"]["message"]
