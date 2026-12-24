import hashlib
from datetime import UTC, datetime, timedelta

from app.core.db import engine
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyReview,
    AgentAssemblyRun,
    CapabilityTemplate,
    Project,
    Tenant,
)
from app.services import (
    adoption_stats,
    ai_prompt_history,
    ai_prompt_store,
    ai_requirement_chat_run,
    ai_requirement_service,
)
from sqlmodel import Session, select
from tests.test_agent_assembly import _atom, _intent, _project, _seed_assets, _seed_template


def test_chat_run_persists_prompt_version(client, monkeypatch):
    template = _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    response = client.post(
        "/api/v1/capabilities/bindings",
        json={"atom_id": atom["id"], "template_id": template["id"], "object_type": "商品"},
    )
    assert response.status_code == 200, response.text
    project = _project(client)
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda payload: {"ok": True, "model": "test/model", "data": {"reply": "好"}},
    )
    run = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "客户要新增商品"},
    )
    assert run.status_code == 200, run.text

    with Session(engine) as session:
        stored = session.get(AgentAssemblyRun, run.json()["run"]["id"])
        assert stored is not None
        assert stored.prompt_version == ai_requirement_chat_run.requirement_prompt_version()
        assert len(stored.prompt_version or "") == 8


def test_intent_run_keeps_prompt_version_null(client):
    """intent 路径不读提示词文件，不写版本号，统计里归到「未记录」。"""
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    run = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "intent": _intent()},
    )
    assert run.status_code == 200, run.text
    with Session(engine) as session:
        stored = session.get(AgentAssemblyRun, run.json()["run"]["id"])
        assert stored is not None and stored.prompt_version is None


def test_prompt_version_follows_published_prompt(tmp_path, monkeypatch):
    published = tmp_path / "prompts"
    published.mkdir()
    target = published / "requirement.md"
    monkeypatch.setattr(ai_prompt_store, "PUBLISHED_DIR", published)
    monkeypatch.setattr(ai_prompt_history, "HISTORY_DIR", tmp_path / "prompt-history")
    target.write_text("版本一\n", encoding="utf-8")
    first = ai_requirement_chat_run.requirement_prompt_version()
    target.write_text("版本二\n", encoding="utf-8")
    second = ai_requirement_chat_run.requirement_prompt_version()
    expected = hashlib.sha256("版本二\n".encode()).hexdigest()[:8]
    assert first != second and second == expected


def _tenant_id() -> str:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        return tenant.id


def _seed_run(
    session: Session,
    *,
    tenant_id: str,
    project: Project,
    template: CapabilityTemplate,
    created_at: datetime,
    candidates: list[tuple[str, str | None]],  # (name, decision)
    prompt_version: str | None = None,
) -> AgentAssemblyRun:
    run = AgentAssemblyRun(
        tenant_id=tenant_id,
        project_id=project.id,
        input_text="统计用例",
        status="pending_review",
        prompt_version=prompt_version,
        created_at=created_at,
    )
    session.add(run)
    session.flush()
    for name, decision in candidates:
        candidate = AgentAssemblyCandidate(
            tenant_id=tenant_id,
            run_id=run.id,
            template_id=template.id,
            object_type="商品",
            object_label=name,
            proposed_config={"name": name},
            status="pending_review",
        )
        if decision == "approve":
            candidate.status = "approved"
        elif decision == "reject":
            candidate.status = "rejected"
        session.add(candidate)
        session.flush()
        if decision in {"approve", "reject"}:
            session.add(
                AgentAssemblyReview(
                    tenant_id=tenant_id,
                    candidate_id=candidate.id,
                    reviewer_id="tester",
                    decision=decision,
                )
            )
    session.commit()
    return run


def test_adoption_stats_rate_rerise_and_zero_candidate(client):
    template = _seed_template(client)
    tenant_id = _tenant_id()
    with Session(engine) as session:
        project = Project(tenant_id=tenant_id, code="P-STATS", name="统计项目")
        session.add(project)
        session.commit()
        session.refresh(project)
        template_row = session.get(CapabilityTemplate, template["id"])
        assert template_row is not None
        base = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)
        _seed_run(
            session,
            tenant_id=tenant_id,
            project=project,
            template=template_row,
            created_at=base,
            candidates=[("订单导出", "approve"), ("报表", None)],
            prompt_version="v-test01",
        )
        # 同名（规范化后）的驳回候选落在同一项目 → 记一条重提
        _seed_run(
            session,
            tenant_id=tenant_id,
            project=project,
            template=template_row,
            created_at=base + timedelta(days=1),
            candidates=[("订单导出 ", "reject"), ("无关功能", "reject")],
            prompt_version="v-test01",
        )
        # 零候选轮次
        _seed_run(
            session,
            tenant_id=tenant_id,
            project=project,
            template=template_row,
            created_at=base + timedelta(days=2),
            candidates=[],
            prompt_version="v-test02",
        )

        report = adoption_stats.compute_adoption(session, tenant_id)

    overall = report.overall.as_dict()
    assert overall["runs"] == 3
    assert overall["candidates"] == 4
    assert overall["reviewed"] == 3
    assert overall["approved"] == 1
    assert overall["rejected"] == 2
    assert overall["adoption_rate"] == round(1 / 3, 4)
    assert overall["zero_candidate_runs"] == 1
    assert report.resubmitted == 1

    by_version = {row.label: row.as_dict() for row in report.by_version}
    assert by_version["v-test01"]["runs"] == 2
    assert by_version["v-test02"]["zero_candidate_runs"] == 1
    assert sum(row.runs for row in report.by_week) == 3
    assert report.by_project[0].label == "统计项目"


def test_adoption_stats_isolates_tenants(client):
    template = _seed_template(client)
    tenant_id = _tenant_id()
    with Session(engine) as session:
        other = Tenant(code="other-stats", name="另一个租户")
        session.add(other)
        session.commit()
        session.refresh(other)
        project = Project(tenant_id=tenant_id, code="P-OWN", name="本租户项目")
        other_project = Project(tenant_id=other.id, code="P-OTHER", name="外租户项目")
        session.add(project)
        session.add(other_project)
        session.commit()
        session.refresh(project)
        session.refresh(other_project)
        template_row = session.get(CapabilityTemplate, template["id"])
        assert template_row is not None
        _seed_run(
            session,
            tenant_id=tenant_id,
            project=project,
            template=template_row,
            created_at=datetime(2026, 12, 8, 3, 0, tzinfo=UTC),
            candidates=[("本租户功能", "approve")],
        )
        _seed_run(
            session,
            tenant_id=other.id,
            project=other_project,
            template=template_row,
            created_at=datetime(2026, 12, 8, 4, 0, tzinfo=UTC),
            candidates=[("外租户功能", "reject"), ("外租户功能二", "reject")],
        )

        report = adoption_stats.compute_adoption(session, tenant_id)

    assert report.overall.runs == 1
    assert report.overall.reviewed == 1
    assert report.overall.rejected == 0
