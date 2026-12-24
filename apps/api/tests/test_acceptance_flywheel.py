"""验收标准全链路闭环测试：装配自带验收、逐条起草接口、资产成长吸收验收标准。"""

from __future__ import annotations

from app.core.actor import Actor
from app.core.db import engine
from app.core.rls_context import bind_tenant
from app.models import AtomVersion, CandidateRequirement, Tenant
from app.services import ai_requirement_service, candidate_service
from sqlmodel import Session, select


def test_greenfield_assembly_persists_acceptance_overrides(client, monkeypatch):
    """AI 共创功能带 acceptance 字段时，自动落库到 ProjectRequirement.acceptance_overrides。"""
    proj = client.post(
        "/api/v1/projects",
        json={"code": "P-ACC-ASM", "name": "验收自带测试", "endpoints": ["客户 H5"]},
    ).json()
    pid = proj["id"]

    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "model": "test-model",
            "data": {
                "phase": "assemble",
                "reply": "已装配功能并附带验收标准。",
                "questions": [],
                "system_features": [
                    {
                        "name": "主推卡展示列表",
                        "module_l1": "推广页",
                        "origin": "greenfield",
                        "priority": "P1",
                        "terminal": "客户 H5",
                        "role": "访客",
                        "layer": "frontend",
                        "page": "信用卡推广页",
                        "description": "展示主推信用卡年费与核心卖点。",
                        "estimate": {"frontend": 3, "design": 1},
                        "acceptance": [
                            "打开客户 H5 推广页即可看到全部主推卡名称、年费与卖点，无空白错位。"
                        ],
                    }
                ],
            },
        },
    )

    resp = client.post(
        "/api/v1/agent/chat",
        json={"project_id": pid, "message": "做一个信用卡推广静态 H5 页面"},
    )
    assert resp.status_code == 200, resp.text

    detail = client.get(f"/api/v1/projects/{pid}").json()
    assert len(detail["requirements"]) == 1
    overrides = detail["requirements"][0]["acceptance_overrides"]
    assert len(overrides) == 1
    assert overrides[0]["scenario"] == (
        "打开客户 H5 推广页即可看到全部主推卡名称、年费与卖点，无空白错位。"
    )


def test_draft_acceptance_endpoint_returns_tailored_per_requirement_drafts(client):
    """逐条起草接口为每条需求生成贴合各自名称与说明的专属验收草稿。"""
    proj = client.post(
        "/api/v1/projects",
        json={"code": "P-ACC-DRAFT", "name": "逐条起草测试", "endpoints": ["客户 H5"]},
    ).json()
    pid = proj["id"]
    r1 = client.post(
        f"/api/v1/projects/{pid}/requirements",
        json={
            "name": "主推卡列表",
            "origin": "greenfield",
            "terminal": "客户 H5",
            "role": "访客",
            "page_name": "推广首页",
            "description": "按配置顺序展示主推信用卡卖点与年费。",
        },
    ).json()
    r2 = client.post(
        f"/api/v1/projects/{pid}/requirements",
        json={
            "name": "常见问答折叠展开",
            "origin": "greenfield",
            "terminal": "客户 H5",
            "role": "访客",
            "page_name": "常见问答",
            "description": "点击问题标题可展开或收起对应解答。",
        },
    ).json()

    resp = client.post(
        f"/api/v1/projects/{pid}/closure-review/draft-acceptance",
        json={"requirement_ids": [r1["id"], r2["id"]]},
    )
    assert resp.status_code == 200, resp.text
    drafts = resp.json()["drafts"]
    assert r1["id"] in drafts and r2["id"] in drafts
    assert drafts[r1["id"]] != drafts[r2["id"]]
    assert "主推卡列表" in drafts[r1["id"]]
    assert "常见问答折叠展开" in drafts[r2["id"]]


def test_accept_candidate_absorbs_draft_acceptance_and_scope(client):
    """资产成长审核采纳候选项入标准库时，默认完整吸收草案中的验收标准与终端角色。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant)).first()
        assert tenant is not None
        bind_tenant(session, tenant.id)
        actor = Actor(user_id="reviewer-1", tenant_id=tenant.id, role="admin", name="管理员")
        cand = CandidateRequirement(
            tenant_id=tenant.id,
            raw_text="推广卡片展示",
            statement="展示主推卡片及卖点。",
            module_path="通用/内容/展示",
            terminals=["客户 H5"],
            roles=["访客"],
            review_status="pending",
            draft={
                "code": "REQ-ABSORB-01",
                "name": "推广卡片展示",
                "statement": "展示主推卡片及卖点。",
                "acceptance": ["打开客户 H5 完整展示卡片卖点且点击可跳转详情。"],
            },
        )
        session.add(cand)
        session.commit()
        session.refresh(cand)

        accepted = candidate_service.accept_candidate(
            session,
            actor,
            cand.id,
            code="REQ-ABSORB-01",
            name="推广卡片展示",
            module_path="通用/内容/展示",
        )
        assert accepted.matched_atom_id is not None
        ver = session.exec(
            select(AtomVersion).where(AtomVersion.atom_id == accepted.matched_atom_id)
        ).first()
        assert ver is not None
        assert len(ver.acceptance) == 1
        assert ver.acceptance[0]["then"] == "打开客户 H5 完整展示卡片卖点且点击可跳转详情。"
        assert ver.scope == {"terminals": ["客户 H5"], "roles": ["访客"]}
