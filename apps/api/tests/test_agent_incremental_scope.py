"""增量装配与项目级流程的契约测试。

保护三条用户可见承诺：
1. 多轮对话只在清单上做增量——不重复提议、不重复入单；
2. 未采纳候选跨轮持续可见（项目级待审池），不会随选中轮次消失；
3. 流程由模型结构化产出并落成草稿，人工确认后才生效，且刷新后仍在。
"""

import json
from typing import Any

from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    AppUser,
    Atom,
    AtomVersion,
    CapabilityTemplate,
    ProjectRequirement,
    Tenant,
)
from app.schemas.capability import AssemblyChatRequest
from app.services import (
    ai_requirement_service,
    ai_requirement_tools,
)
from sqlmodel import Session, select


def _project(client) -> dict:
    response = client.post("/api/v1/projects", json={"code": "P-INCREMENTAL", "name": "增量装配"})
    assert response.status_code == 200, response.text
    return response.json()


def _chat(client, monkeypatch, project_id: str, message: str, data: dict[str, Any]) -> dict:
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {"ok": True, "model": "test-model", "data": data},
    )
    response = client.post(
        "/api/v1/agent/chat", json={"project_id": project_id, "message": message}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _approve(client, candidate_id: str) -> dict:
    response = client.post(
        f"/api/v1/agent/candidates/{candidate_id}/review",
        json={"decision": "approve", "force": True},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _queue(client, project_id: str) -> list[dict]:
    response = client.get(
        "/api/v1/agent/review-queue", params={"project_id": project_id, "limit": 100}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _features(*names: str, module: str = "商品管理") -> list[dict]:
    return [
        {
            "module_l1": module,
            "module_l2": "",
            "name": name,
            "origin": "greenfield",
            "priority": "P1",
            "description": f"{name}说明",
            "terminal": "网页端",
            "role": "店长",
            "layer": "both",
            "page": f"{name}页",
            "acceptance": [f"{name}后列表显示最新内容"],
            "estimate": {
                "product": 1,
                "design": 1,
                "frontend": 2,
                "backend": 2,
                "test": 1,
            },
        }
        for name in names
    ]


def _flow_steps(*labels: str) -> list[dict]:
    return [{"label": label, "role": "商务", "step_type": "process"} for label in labels]


def _flow(title: str, *labels: str) -> dict:
    return {
        "title": title,
        "steps": _flow_steps(*labels),
        "related_requirement_codes": [],
    }


def _flows(client, project_id: str) -> list[dict]:
    response = client.get(f"/api/v1/projects/{project_id}/flows")
    assert response.status_code == 200, response.text
    return response.json()


def test_second_turn_only_adds_new_features(client, monkeypatch):
    """模型第二轮又给了完整清单时，服务端只落真正新增的候选。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": _features("商品列表", "新增商品")},
    )
    assert {row["object_label"] for row in first["candidates"]} == {"商品列表", "新增商品"}
    assert first["auto_applied_count"] == 2

    # 第二轮模型不听话地又给了整套清单；服务端只落真正新增的候选并自动入表。
    second = _chat(
        client,
        monkeypatch,
        project["id"],
        "再加一个库存盘点",
        {
            "reply": "补充盘点",
            "questions": [],
            "system_features": _features("商品列表", "新增商品", "库存盘点"),
        },
    )
    assert {row["object_label"] for row in second["candidates"]} == {"库存盘点"}
    assert second["auto_applied_count"] == 1
    assert _queue(client, project["id"]) == []

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert {row["name"] for row in detail["requirements"]} == {"商品列表", "新增商品", "库存盘点"}


def test_pending_candidates_are_fed_back_to_the_model(client, monkeypatch):
    """未采纳候选必须能被模型查到，否则它会认为项目还是空的而整套重提。

    初始 payload 只给计数摘要；明细通过 inspect_project_scope 按需检索。
    """
    project = _project(client)
    _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": _features("商品列表")},
    )
    _legacy_pending_candidate(project["id"], "待审盘点")

    captured: dict[str, Any] = {}

    def _capture(payload: dict[str, Any]) -> dict[str, Any]:
        captured.update(payload)
        return {"ok": True, "model": "test-model", "data": {"reply": "好", "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", _capture)
    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "再加一个盘点"},
    )
    assert response.status_code == 200, response.text

    assert captured["assembly_mode"] == "increment"
    assert captured["scope_counts"] == {"included": 1, "pending": 1}
    # 明细不再塞进初始上下文，避免超过 40 条后被硬截断。
    assert "待审盘点" not in json.dumps(captured, ensure_ascii=False)

    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")
        scope = ai_requirement_tools.inspect_project_scope(
            session, actor, project["id"], query="盘点"
        )
    assert [row["name"] for row in scope["pending_candidates"]] == ["待审盘点"]
    assert scope["requirements"] == []


def test_approve_does_not_duplicate_existing_requirement(client, monkeypatch):
    """单条采纳也必须服务端查重：换个标点或同标准功能编码都不许重复入单。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": _features("新增商品")},
    )
    assert first["candidates"][0]["status"] == "approved"

    second = _chat(
        client,
        monkeypatch,
        project["id"],
        "商品那块再加个说明",
        {"reply": "补充", "questions": [], "system_features": _features("新增商品。")},
    )
    # 归一化后同名，本轮不应再产生候选。
    assert second["candidates"] == []

    # 强制造一个同名候选走采纳路径，验证服务端兜底不新建需求。
    third = _chat(
        client,
        monkeypatch,
        project["id"],
        "再来一次",
        {"reply": "补充", "questions": [], "system_features": _features("新增商品")},
    )
    assert third["candidates"] == []
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert [row["name"] for row in detail["requirements"]] == ["新增商品"]


def _legacy_pending_candidate(project_id: str, name: str) -> str:
    """直接造一条历史遗留的待审候选（跨轮去重上线前留下的重复项）。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        template = session.exec(
            select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant.id)
        ).first()
        assert template is not None
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project_id,
            actor_id="agent",
            input_text="历史轮次",
            status="pending_review",
        )
        session.add(run)
        session.flush()
        candidate = AgentAssemblyCandidate(
            tenant_id=tenant.id,
            run_id=run.id,
            template_id=template.id,
            object_type=name,
            object_label=name,
            proposed_config={
                "name": name,
                "module_l1": "商品管理",
                "origin": "greenfield",
                "priority": "P1",
                "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
                "estimate_total": 7,
            },
            status="pending_review",
        )
        session.add(candidate)
        session.commit()
        return candidate.id


def test_approve_supersedes_duplicate_candidate_from_legacy_run(client, monkeypatch):
    """历史轮次遗留的同名候选被采纳时，候选置 superseded 且不新建需求。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": _features("新增商品")},
    )
    assert first["candidates"][0]["status"] == "approved"

    leftover_id = _legacy_pending_candidate(project["id"], "新增商品")
    result = _approve(client, leftover_id)

    assert result["deduped"] is True
    assert result["candidate"]["status"] == "superseded"
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert [row["name"] for row in detail["requirements"]] == ["新增商品"]


def test_flows_land_as_draft_and_need_human_confirm(client, monkeypatch):
    """流程是模型的结构化产出：落草稿、人工确认生效、跨轮 upsert、确认件可被 AI 覆盖。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "门店报货要店长审核",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": _features("报货单"),
            "flows": [_flow("报货审批", "门店提交", "店长审核", "仓库发货")],
        },
    )
    assert len(first["run"]["assistant_flows"]) == 1

    rows = _flows(client, project["id"])
    assert len(rows) == 1
    assert rows[0]["status"] == "draft"
    assert rows[0]["source"] == "agent"
    assert [step["label"] for step in rows[0]["steps"]] == ["门店提交", "店长审核", "仓库发货"]
    assert rows[0]["steps"][0]["stepType"] == "process"
    flow_id = rows[0]["id"]

    # 第二轮同名流程给更新后的完整节点：更新同一行，不新增同义流程。
    _chat(
        client,
        monkeypatch,
        project["id"],
        "审核前加一道财务复核",
        {
            "reply": "流程更新",
            "questions": [],
            "system_features": [],
            "flows": [_flow("报货审批", "门店提交", "店长审核", "财务复核", "仓库发货")],
        },
    )
    rows = _flows(client, project["id"])
    assert len(rows) == 1
    assert len(rows[0]["steps"]) == 4

    confirmed = client.post(f"/api/v1/projects/{project['id']}/flows/{flow_id}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert "skipped_confirmed" not in first["flows"]

    # 已确认流程同样被 AI 覆盖：内容变了，status 回到 draft 等人工重新确认。
    third = _chat(
        client,
        monkeypatch,
        project["id"],
        "流程简化一下",
        {
            "reply": "简化",
            "questions": [],
            "system_features": [],
            "flows": [_flow("报货审批", "门店提交", "仓库发货")],
        },
    )
    rows = _flows(client, project["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == flow_id
    assert rows[0]["status"] == "draft"
    assert [step["label"] for step in rows[0]["steps"]] == ["门店提交", "仓库发货"]
    assert rows[0]["assembly_run_id"] == third["run"]["id"]
    assert [row["id"] for row in third["flows"]["updated"]] == [flow_id]
    assert rows[0]["source"] == "agent"


def test_confirmed_flow_is_overwritten_by_agent_with_backfilled_step_fields(client, monkeypatch):
    """已确认流程被同名提案覆盖：节点取本轮列表、缺省字段从旧节点回填、status 回 draft。"""
    project = _project(client)
    _chat(
        client,
        monkeypatch,
        project["id"],
        "门店报货要店长审核",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": _features("报货单"),
            "flows": [
                {
                    "title": "报货审批",
                    "steps": [
                        {
                            "label": "门店提交",
                            "role": "门店",
                            "step_type": "process",
                            "sla": "2小时",
                        },
                        {"label": "店长审核", "role": "店长", "step_type": "approval"},
                    ],
                }
            ],
        },
    )
    flow_id = _flows(client, project["id"])[0]["id"]
    assert (
        client.post(f"/api/v1/projects/{project['id']}/flows/{flow_id}/confirm").status_code == 200
    )

    second = _chat(
        client,
        monkeypatch,
        project["id"],
        "给报货审批加一个财务复核节点",
        {
            "reply": "已加节点",
            "questions": [],
            "system_features": [],
            "flows": [
                {
                    "title": "报货审批",
                    "related_requirement_codes": ["R-1"],
                    "steps": [{"label": "门店提交"}, {"label": "店长审核"}, {"label": "财务复核"}],
                }
            ],
        },
    )
    row = _flows(client, project["id"])[0]
    assert row["id"] == flow_id
    assert [step["label"] for step in row["steps"]] == ["门店提交", "店长审核", "财务复核"]
    assert row["steps"][0] == {
        "label": "门店提交",
        "role": "门店",
        "stepType": "process",
        "sla": "2小时",
    }
    assert row["steps"][1] == {"label": "店长审核", "role": "店长", "stepType": "approval"}
    assert "role" not in row["steps"][2]
    assert row["status"] == "draft"
    assert row["assembly_run_id"] == second["run"]["id"]
    assert row["related_requirement_codes"] == ["R-1"]


def test_manual_confirmed_flow_is_overwritten_and_keeps_source(client, monkeypatch):
    """人工新增的已确认流程同样可被 AI 覆盖，source 保持 manual、status 回 draft。"""
    project = _project(client)
    created = client.post(
        f"/api/v1/projects/{project['id']}/flows",
        json={
            "title": "退换货流程",
            "steps": [{"label": "客户申请"}, {"label": "客服审核"}, {"label": "仓库退款"}],
        },
    )
    assert created.status_code == 200, created.text
    flow_id = created.json()["id"]

    second = _chat(
        client,
        monkeypatch,
        project["id"],
        "给退换货流程加一个财务复核节点",
        {
            "reply": "已加节点",
            "questions": [],
            "system_features": [],
            "flows": [_flow("退换货流程", "客户申请", "客服审核", "财务复核", "仓库退款")],
        },
    )
    row = _flows(client, project["id"])[0]
    assert row["id"] == flow_id
    assert [step["label"] for step in row["steps"]] == [
        "客户申请",
        "客服审核",
        "财务复核",
        "仓库退款",
    ]
    assert row["status"] == "draft"
    assert row["source"] == "manual"
    assert row["assembly_run_id"] == second["run"]["id"]


def test_confirm_flow_is_human_only(client, monkeypatch):
    """人工门禁不变：模型输出里写 status=confirmed 不会生效，只有确认接口能置为 confirmed。"""
    project = _project(client)
    _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个报货流程",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": _features("报货单"),
            "flows": [
                {
                    "title": "报货审批",
                    "status": "confirmed",
                    "steps": _flow_steps("门店提交", "店长审核"),
                }
            ],
        },
    )
    assert _flows(client, project["id"])[0]["status"] == "draft"

    # 覆盖已确认流程之后，也只能由确认接口重新置为 confirmed。
    flow_id = _flows(client, project["id"])[0]["id"]
    assert (
        client.post(f"/api/v1/projects/{project['id']}/flows/{flow_id}/confirm").status_code == 200
    )
    _chat(
        client,
        monkeypatch,
        project["id"],
        "再加一个仓库发货节点",
        {
            "reply": "已加节点",
            "questions": [],
            "system_features": [],
            "flows": [
                {
                    "title": "报货审批",
                    "status": "confirmed",
                    "steps": _flow_steps("门店提交", "店长审核", "仓库发货"),
                }
            ],
        },
    )
    assert _flows(client, project["id"])[0]["status"] == "draft"


def test_flow_step_fields_are_backfilled_by_label_on_update(client, monkeypatch):
    """模型只回写 label 时，原有节点的 role / stepType / sla 不能跨轮丢失。"""
    project = _project(client)
    _chat(
        client,
        monkeypatch,
        project["id"],
        "门店报货要店长审核",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": _features("报货单"),
            "flows": [
                {
                    "title": "报货审批",
                    "steps": [
                        {
                            "label": "门店提交",
                            "role": "门店",
                            "step_type": "process",
                            "sla": "2小时",
                        },
                        {
                            "label": "店长审核",
                            "role": "店长",
                            "step_type": "approval",
                            "sla": "1天",
                        },
                    ],
                }
            ],
        },
    )

    # 第二轮只给 label，并显式修改其中一条的 role：缺省字段回填，显式字段以本轮为准。
    _chat(
        client,
        monkeypatch,
        project["id"],
        "审核人改成区域经理，再加一道仓库发货",
        {
            "reply": "流程更新",
            "questions": [],
            "system_features": [],
            "flows": [
                {
                    "title": "报货审批",
                    "steps": [
                        {"label": "门店提交"},
                        {"label": "店长审核", "role": "区域经理"},
                        {"label": "仓库发货"},
                    ],
                }
            ],
        },
    )

    steps = _flows(client, project["id"])[0]["steps"]
    assert [step["label"] for step in steps] == ["门店提交", "店长审核", "仓库发货"]
    assert steps[0]["role"] == "门店"
    assert steps[0]["stepType"] == "process"
    assert steps[0]["sla"] == "2小时"
    assert steps[1]["role"] == "区域经理"
    assert steps[1]["stepType"] == "approval"
    assert steps[1]["sla"] == "1天"
    assert "role" not in steps[2] and "stepType" not in steps[2]


def test_existing_flow_steps_are_sent_back_to_the_model(client):
    """模型看得到已有流程节点，增量更新时不会凭标题重写丢节点。"""
    project = _project(client)
    created = client.post(
        f"/api/v1/projects/{project['id']}/flows",
        json={
            "title": "退换货流程",
            "steps": [{"label": "客户申请"}, {"label": "客服审核"}, {"label": "仓库退款"}],
        },
    )
    assert created.status_code == 200, created.text

    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")
        payload = ai_requirement_service.prepare_chat_stream(
            session,
            actor,
            AssemblyChatRequest(project_id=project["id"], message="给退换货流程加一个财务复核"),
        )
    assert payload["flows"] == [
        {
            "title": "退换货流程",
            "status": "confirmed",
            "steps": ["客户申请", "客服审核", "仓库退款"],
        }
    ]


def test_payload_building_does_not_query_module_variants(client, monkeypatch):
    """init payload 只用 L1 索引，不再为丢弃的 L2 目录多查一次模块表。"""
    project = _project(client)
    calls: list[tuple] = []

    def record(*args, **kwargs):
        calls.append((args, kwargs))
        return []

    monkeypatch.setattr(ai_requirement_service, "list_module_variants", record)
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")
        payload = ai_requirement_service.prepare_chat_stream(
            session,
            actor,
            AssemblyChatRequest(project_id=project["id"], message="做一个报货系统"),
        )
    assert calls == []
    assert payload["catalog"] == {"solutions": []}


def test_manual_flow_persists_on_the_project(client):
    """手工补的流程存项目级实体，重新拉取仍在（不再依赖浏览器会话存储）。"""
    project = _project(client)
    created = client.post(
        f"/api/v1/projects/{project['id']}/flows",
        json={
            "title": "退换货流程",
            "steps": [{"label": "客户申请"}, {"label": "客服审核"}, {"label": "仓库退款"}],
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "confirmed"
    assert created.json()["source"] == "manual"

    rows = _flows(client, project["id"])
    assert [row["title"] for row in rows] == ["退换货流程"]


def test_change_ops_update_and_remove_existing_requirement(client, monkeypatch):
    """AI 的修改/移除提议改的是既有需求，不新建条目。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": _features("商品列表", "新增商品")},
    )
    assert first["auto_applied_count"] == 2
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    target = next(row for row in detail["requirements"] if row["name"] == "新增商品")

    update_turn = _chat(
        client,
        monkeypatch,
        project["id"],
        "新增商品要带规格",
        {
            "reply": "改一下",
            "questions": [],
            "system_features": [
                {
                    "module_l1": "商品管理",
                    "module_l2": "",
                    "name": "新增商品（含规格）",
                    "op": "update",
                    "target_code": target["code"],
                    "priority": "P0",
                    "description": "改后说明",
                    "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
                }
            ],
        },
    )
    assert update_turn["auto_applied_count"] == 0
    change_candidate = update_turn["candidates"][0]
    assert change_candidate["change_type"] == "update"
    assert change_candidate["status"] == "pending_review"
    assert change_candidate["target_code"] == target["code"]

    result = _approve(client, change_candidate["id"])
    assert result["change_type"] == "update"
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert len(detail["requirements"]) == 2
    updated = next(row for row in detail["requirements"] if row["id"] == target["id"])
    assert updated["name"] == "新增商品（含规格）"
    assert updated["priority"] == "P0"

    remove_turn = _chat(
        client,
        monkeypatch,
        project["id"],
        "商品列表不要了",
        {
            "reply": "移除",
            "questions": [],
            "system_features": [
                {
                    "module_l1": "商品管理",
                    "module_l2": "",
                    "name": "商品列表",
                    "op": "remove",
                    "target_name": "商品列表",
                }
            ],
        },
    )
    assert remove_turn["auto_applied_count"] == 0
    remove_candidate = remove_turn["candidates"][0]
    assert remove_candidate["change_type"] == "remove"
    assert remove_candidate["status"] == "pending_review"
    _approve(client, remove_candidate["id"])

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    removed = next(row for row in detail["requirements"] if row["name"] == "商品列表")
    assert removed["status"] == "excluded"
    assert len(detail["requirements"]) == 2


def test_unresolved_change_target_is_rejected(client, monkeypatch):
    """模型指向不存在的需求时整轮打回，不静默改动也不新建条目。"""
    project = _project(client)
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test-model",
            "data": {
                "reply": "好",
                "questions": [],
                "system_features": [
                    {
                        "module_l1": "合同管理",
                        "module_l2": "",
                        "name": "电子签章",
                        "op": "remove",
                        "target_name": "电子签章",
                    }
                ],
            },
        },
    )
    response = client.post(
        "/api/v1/agent/chat", json={"project_id": project["id"], "message": "把电子签章删掉"}
    )
    assert response.status_code == 502, response.text
    assert "在项目里找不到" in response.json()["error"]["message"]
    assert _queue(client, project["id"]) == []


def test_model_terminal_and_role_reach_the_requirement(client, monkeypatch):
    """模型给出的使用端与角色必须落到需求上，否则页面清单只能靠猜。"""
    project = _project(client)
    features = _features("医保办事指南展示")
    features[0]["terminal"] = "微信小程序"
    features[0]["role"] = "参保用户"
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个医保小程序",
        {"reply": "已建盘", "questions": [], "system_features": features},
    )
    candidate = first["candidates"][0]
    assert candidate["proposed_config"]["terminal"] == "微信小程序"
    assert candidate["proposed_config"]["role"] == "参保用户"
    assert candidate["status"] == "approved"

    with Session(engine) as session:
        row = session.exec(
            select(ProjectRequirement).where(ProjectRequirement.project_id == project["id"])
        ).one()
        assert row.terminal == "微信小程序"
        assert row.role == "参保用户"


def test_terminal_and_role_are_required(client, monkeypatch):
    """模型没给端或角色时不许留空兜底：整轮打回，要求补齐。"""
    project = _project(client)
    for missing in ("terminal", "role"):
        features = _features("商品列表")
        features[0].pop(missing)
        monkeypatch.setattr(
            ai_requirement_service,
            "_invoke_agent",
            lambda _payload, features=features: {
                "ok": True,
                "model": "test-model",
                "data": {"reply": "已建盘", "questions": [], "system_features": features},
            },
        )
        response = client.post(
            "/api/v1/agent/chat",
            json={"project_id": project["id"], "message": "做一个门店报货系统"},
        )
        assert response.status_code == 502, response.text
        assert "缺少" in response.json()["error"]["message"]
    assert _queue(client, project["id"]) == []


def test_inspect_project_scope_returns_all_requirements_beyond_forty(client, monkeypatch):
    """项目已纳入需求超过 40 条时，模型按需检索仍能拿到全量且不重复提议。"""
    project = _project(client)
    atom = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-SCOPE-BULK",
            "name": "批量范围功能",
            "statement": "批量范围功能的说明",
            "module_path": "批量/范围",
            "estimate": {"backend": 1},
        },
    )
    assert atom.status_code == 200, atom.text
    version_id = atom.json()["current_version"]["id"]
    # API 新建的是草稿版本；项目范围只对已发布版本回传模块路径（B）。
    with Session(engine) as session:
        version = session.get(AtomVersion, version_id)
        atom_row = session.get(Atom, atom.json()["id"])
        assert version is not None and atom_row is not None
        version.status = "published"
        atom_row.status = "published"
        session.add(version)
        session.add(atom_row)
        session.commit()
    for index in range(45):
        created = client.post(
            f"/api/v1/projects/{project['id']}/requirements",
            json={
                "code": f"R-BULK-{index:03d}",
                "name": f"批量需求{index:02d}",
                "atom_version_id": version_id,
            },
        )
        assert created.is_success, created.text

    captured: dict[str, Any] = {}
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda payload: (
            captured.update(payload)
            or {"ok": True, "model": "test", "data": {"reply": "已核对", "questions": []}}
        ),
    )
    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "继续补充"},
    )
    assert response.status_code == 200, response.text
    assert captured["scope_counts"] == {"included": 45, "pending": 0}
    assert captured["module_scope"] == [{"module": "批量", "count": 45}]
    assert "批量需求44" not in json.dumps(captured, ensure_ascii=False)

    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")
        scope = ai_requirement_tools.inspect_project_scope(
            session, actor, project["id"], query="批量需求44"
        )
    assert scope["requirements_total"] == 1
    assert scope["requirements"][0]["code"] == "R-BULK-044"
