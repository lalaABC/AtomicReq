"""Contract tests for G1 (Greenfield Item), G8 (can_view_cost), and G10 (effort formulas)."""

from io import BytesIO

import pytest
from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import Tenant
from app.services import audit_service, closure_review_service
from app.services.ai_requirement_project_scope import _project_requirements
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import (
    apply_shared_backend_factor,
    calculate_promotion_roi,
    canonical_hash,
    hours_to_days,
)
from docx import Document
from sqlmodel import Session, select

from document_generation_helpers import archive_writer


def _pass_closure(project_id: str) -> None:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        actor = Actor(user_id="dev-admin", tenant_id=tenant.id, role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, actor, project_id)
        session.add(
            audit_service.record(
                session,
                actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=project_id,
                action="reviewed",
                after={
                    "scope_hash": canonical_hash(scope),
                    "verdict": "closed",
                    "summary": "测试前置闭环通过。",
                    "issues": [],
                    "model": "test/closure",
                    "round": 1,
                    "waived_count": 0,
                },
            )
        )
        session.commit()


def _create_project(client, code: str = "PRJ-GF-001", name: str = "冷链新赛道售前项目") -> dict:
    resp = client.post(
        "/api/v1/projects",
        json={
            "code": code,
            "name": name,
            "industry": "生鲜冷链",
            "region": "华东",
            "stage": "discovery",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _check_archive(client, project_id):
    # 项目共创项没有标准库版本，仍须按业务域和分组进入 AI 输入及归档。
    with archive_writer() as writer:
        doc_resp = client.post(
            f"/api/v1/projects/{project_id}/documents/assemble",
            json={"template_key": "requirement_spec", "content_version": "1.0.0"},
        )
        assert doc_resp.status_code == 200, doc_resp.text
        writer.assert_called_once()
        feature = writer.call_args.args[0]["requirements"][0]
        assert feature["group"] == "冷链履约" and feature["subgroup"] == "温控监控"
        assert feature["source"] == "库外共创" and not feature["is_standard"]
    markdown = doc_resp.json()["markdown"]
    assert "4.1 冷链履约" in markdown and "温控监控" in markdown
    assert "三温区独立阈值" in markdown and "FR-01-01" in markdown


def test_greenfield_end_to_end_workspace_prototype_review_and_export(client):
    """Contract: greenfield items without atom_version_id pass Tab 1 -> Tab 4."""
    project = _create_project(client)
    project_id = project["id"]

    # Guardrail: greenfield requires name; standard reuse requires atom_version_id
    bad_gf = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"origin": "greenfield", "name": "   "},
    )
    assert (
        bad_gf.status_code == 400 and bad_gf.json()["error"]["code"] == "GREENFIELD_NAME_REQUIRED"
    )

    bad_reuse = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"code": "REQ-NO-ATOM", "origin": "reuse", "name": "缺原子版本"},
    )
    assert (
        bad_reuse.status_code == 400
        and bad_reuse.json()["error"]["code"] == "ATOM_VERSION_REQUIRED"
    )

    # 1. Create greenfield item without atom_version_id and without explicit code (auto GF-001)
    created = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={
            "origin": "greenfield",
            "name": "多温层冷链车厢温湿度实时告警",
            "custom_module_path": "冷链履约/温控监控",
            "description": "支持冷冻/冷藏/常温三温区独立阈值配置与异常推送。",
            "priority": "P0",
            "terminal": "司机端小程序",
            "role": "冷链调度员",
            "estimate": {
                "product": 4,
                "design": 4,
                "frontend": 12,
                "backend": 16,
                "test": 8,
            },
        },
    )
    assert created.status_code == 200, created.text
    req = created.json()
    assert (
        req["code"] == "GF-001"
        and req["origin"] == "greenfield"
        and req["atom_version_id"] is None
        and req["custom_module_path"] == "冷链履约/温控监控"
        and req["description"] == "支持冷冻/冷藏/常温三温区独立阈值配置与异常推送。"
        and req["estimate"]
        == {
            "product": 4.0,
            "design": 4.0,
            "frontend": 12.0,
            "backend": 16.0,
            "test": 8.0,
        }
    )

    # 2. Project detail & list summary share accurate totals and greenfield metadata
    detail = client.get(f"/api/v1/projects/{project_id}")
    assert detail.status_code == 200, detail.text
    detail_body = detail.json()
    assert (
        detail_body["total_hours"] == 44.0
        and detail_body["included_count"] == 1
        and len(detail_body["requirements"]) == 1
    )
    row = detail_body["requirements"][0]
    assert (
        row["origin"] == "greenfield"
        and row["atom_version_id"] is None
        and row["module_path"] == "冷链履约/温控监控"
        and "三温区独立阈值" in " ".join(row["customer_scope"])
    )

    listing = client.get("/api/v1/projects")
    assert listing.status_code == 200, listing.text
    summary = next(item for item in listing.json()["items"] if item["id"] == project_id)
    assert (
        summary["total_hours"] == 44.0
        and summary["included_count"] == 1
        and summary["standard_count"] == 0
    )

    # 3. Tab 1 AI requirement context (LEFT OUTER JOIN) includes greenfield item
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        actor = Actor(user_id="test-admin", tenant_id=tenant.id, role=ROLE_ADMIN)
        ai_rows = _project_requirements(session, actor, project_id)
    assert (
        len(ai_rows) == 1
        and ai_rows[0]["code"] == "GF-001"
        and ai_rows[0]["origin"] == "greenfield"
        and ai_rows[0]["module_path"] == "冷链履约/温控监控"
    )

    # 4. Tab 3 Prototype package includes greenfield item without dropping it
    pkg_resp = client.get(f"/api/v1/projects/{project_id}/prototype-package")
    assert pkg_resp.status_code == 200, pkg_resp.text
    pkg = pkg_resp.json()
    assert len(pkg["requirements"]) == 1
    pkg_req = pkg["requirements"][0]
    assert (
        pkg_req["code"] == "GF-001"
        and pkg_req["origin"] == "greenfield"
        and pkg_req["moduleName"] == "冷链履约"
        and pkg_req["statement"] == "支持冷冻/冷藏/常温三温区独立阈值配置与异常推送。"
        and pkg_req["actions"] == ["多温层冷链车厢温湿度实时告警"]
    )

    _check_archive(client, project_id)
    _pass_closure(project_id)

    # 6. Tab 4 Snapshot lock -> Reviewer approval with hour adjustment -> Contract export
    submit = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        json={"comment": "含库外共创项提请评审"},
    )
    assert submit.status_code == 200, submit.text
    review = submit.json()
    assert review["total_hours_before"] == 44.0

    approve = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve",
        json={
            "comment": "核定冷链温控后端联调工时",
            "adjustments": [
                {
                    "requirement_id": req["id"],
                    "estimate": {"backend": 20},
                    "reason": "增加物联网 MQTT 设备断线重连处理",
                }
            ],
        },
    )
    assert approve.status_code == 200, approve.text
    approved = approve.json()
    assert approved["status"] == "approved" and approved["total_hours_after"] == 48.0

    # Detail after lock reads approved snapshot cleanly
    locked_detail = client.get(f"/api/v1/projects/{project_id}")
    assert (
        locked_detail.status_code == 200
        and locked_detail.json()["total_hours"] == 48.0
        and locked_detail.json()["requirements"][0]["origin"] == "greenfield"
        and locked_detail.json()["requirements"][0]["module_path"] == "冷链履约/温控监控"
    )

    # Contract DOCX export succeeds and includes greenfield item details
    contract = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert contract.status_code == 200 and contract.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    doc = Document(BytesIO(contract.content))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert (
        "多温层冷链车厢温湿度实时告警" in full_text
        and "冷链履约/温控监控" in full_text
        and "48.00 h" in full_text
    )


def test_effort_formulas_hours_to_days():
    """Contract: 1 person-day = 8 hours, HALF_UP to 2 decimals."""
    assert (
        hours_to_days(0) == 0.0
        and hours_to_days(8) == 1.0
        and hours_to_days(4) == 0.5
        and hours_to_days(10) == 1.25
        and hours_to_days(1) == 0.13
    )
    with pytest.raises(ValueError):
        hours_to_days(-1)


def test_effort_formulas_shared_backend_factor():
    """Contract: multi-terminal shared backend defaults to 1.15x factor."""
    assert (
        apply_shared_backend_factor(0) == 0.0
        and apply_shared_backend_factor(10) == 11.5
        and apply_shared_backend_factor(16) == 18.4
        and apply_shared_backend_factor(20, factor=1.2) == 24.0
    )
    with pytest.raises(ValueError):
        apply_shared_backend_factor(-4)
    with pytest.raises(ValueError):
        apply_shared_backend_factor(8, factor=0)


def test_effort_formulas_promotion_roi():
    """Contract: promotion ROI supports 0.25 / 0.32 / 0.50 and boundary values."""
    roi_default = calculate_promotion_roi(100)
    assert roi_default == {
        "original_hours": 100.0,
        "reuse_factor": 0.32,
        "reuse_hours": 32.0,
        "saved_hours": 68.0,
        "saved_days": 8.5,
        "efficiency_pct": 68.0,
    }

    roi_25 = calculate_promotion_roi(80, reuse_factor=0.25)
    assert roi_25 == {
        "original_hours": 80.0,
        "reuse_factor": 0.25,
        "reuse_hours": 20.0,
        "saved_hours": 60.0,
        "saved_days": 7.5,
        "efficiency_pct": 75.0,
    }

    roi_50 = calculate_promotion_roi(80, reuse_factor=0.50)
    assert roi_50 == {
        "original_hours": 80.0,
        "reuse_factor": 0.5,
        "reuse_hours": 40.0,
        "saved_hours": 40.0,
        "saved_days": 5.0,
        "efficiency_pct": 50.0,
    }

    roi_zero = calculate_promotion_roi(0, reuse_factor=0.32)
    assert roi_zero == {
        "original_hours": 0.0,
        "reuse_factor": 0.32,
        "reuse_hours": 0.0,
        "saved_hours": 0.0,
        "saved_days": 0.0,
        "efficiency_pct": 0.0,
    }

    with pytest.raises(ValueError):
        calculate_promotion_roi(-10)
    with pytest.raises(ValueError):
        calculate_promotion_roi(100, reuse_factor=1.5)
    with pytest.raises(ValueError):
        calculate_promotion_roi(100, reuse_factor=-0.1)


def test_actor_has_no_can_view_cost_redline_remnant():
    """Contract (G8): pure effort-hours redline — Actor must not expose can_view_cost."""
    assert not hasattr(Actor, "can_view_cost")
