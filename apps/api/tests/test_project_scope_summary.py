"""Contract tests for the read-only effective scope summary used by list views."""

from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import ProjectRequirement, Tenant
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from sqlmodel import Session, select

STANDARD_STATEMENT = "已支付未发货订单可由客服发起全额退款，财务复核后原路退回。"
STANDARD_ROLES = ["客服", "财务"]
STANDARD_TERMINALS = ["管理后台"]


def _create_published_atom(
    client,
    *,
    code: str = "REQ-SCOPE-001",
    statement: str = STANDARD_STATEMENT,
    roles: list[str] | None = None,
    terminals: list[str] | None = None,
) -> tuple[dict, str]:
    payload = {
        "code": code,
        "name": "订单退款",
        "statement": statement,
        "module_path": "售后/退款",
        "scope": {
            "terminals": terminals or STANDARD_TERMINALS,
            "roles": roles or STANDARD_ROLES,
        },
        "rules": ["仅未发货订单可退"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        "acceptance": [{"scenario": "未发货退款", "then": "原路退回", "category": "main"}],
    }
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return atom, version_id


def _project_with_standard_requirement(client, version_id: str) -> tuple[dict, dict]:
    project_response = client.post(
        "/api/v1/projects",
        json={"code": "P-SCOPE-001", "name": "三视图同源验证"},
    )
    assert project_response.status_code == 200, project_response.text
    project = project_response.json()
    created = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-SCOPE-001", "atom_version_id": version_id},
    )
    assert created.status_code == 200, created.text
    return project, created.json()


def _row(client, project_id: str, requirement_id: str) -> dict:
    detail = client.get(f"/api/v1/projects/{project_id}")
    assert detail.status_code == 200, detail.text
    return next(row for row in detail.json()["requirements"] if row["id"] == requirement_id)


def test_effective_scope_falls_back_then_prefers_project_values_then_falls_back_on_empty(
    client,
):
    atom, version_id = _create_published_atom(client)
    project, requirement = _project_with_standard_requirement(client, version_id)

    # 1. Protect the real standard-function shape: no project overrides were written.
    row = _row(client, project["id"], requirement["id"])
    assert row["description"] is None
    assert row["role"] is None
    assert row["terminal"] is None
    assert row["effective_scope"] == {
        "description": STANDARD_STATEMENT,
        "roles": STANDARD_ROLES,
        "terminals": STANDARD_TERMINALS,
    }
    assert row["customer_scope"][0] == STANDARD_STATEMENT

    # 2a. Each field falls back independently; setting role only does not change
    # description/terminal backfill.
    mixed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"role": "运营 / 财务"},
    )
    assert mixed.status_code == 200, mixed.text
    row = _row(client, project["id"], requirement["id"])
    assert row["effective_scope"] == {
        "description": STANDARD_STATEMENT,
        "roles": ["运营", "财务"],
        "terminals": STANDARD_TERMINALS,
    }
    assert row["description"] is None
    assert row["terminal"] is None

    # 2b. Custom project values win without mutating the inherited fields.
    patched = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={
            "description": "项目定制说明",
            "role": "运营 / 财务",
            "terminal": "小程序",
        },
    )
    assert patched.status_code == 200, patched.text
    row = _row(client, project["id"], requirement["id"])
    assert row["effective_scope"] == {
        "description": "项目定制说明",
        "roles": ["运营", "财务"],
        "terminals": ["小程序"],
    }
    assert row["customer_scope"][0] == "项目定制说明"

    # 3. Clearing back to empty values restores the pinned-version fallback and does
    # not persist the inherited values into the real override fields.
    cleared = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": "", "role": "", "terminal": ""},
    )
    assert cleared.status_code == 200, cleared.text
    row = _row(client, project["id"], requirement["id"])
    assert row["description"] == ""
    assert row["role"] == ""
    assert row["terminal"] == ""
    assert row["effective_scope"] == {
        "description": STANDARD_STATEMENT,
        "roles": STANDARD_ROLES,
        "terminals": STANDARD_TERMINALS,
    }
    assert row["customer_scope"][0] == STANDARD_STATEMENT


def test_locked_project_effective_scope_is_read_from_approved_snapshot(client):
    atom, version_id = _create_published_atom(client, code="REQ-SCOPE-002")
    project, requirement = _project_with_standard_requirement(client, version_id)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        actor = Actor(user_id="dev-admin", tenant_id=tenant.id, role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, actor, project["id"])
        session.add(
            audit_service.record(
                session,
                actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=project["id"],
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

    submitted = client.post(
        f"/api/v1/projects/{project['id']}/reviews", json={"comment": "锁定范围"}
    )
    assert submitted.status_code == 200, submitted.text
    review = submitted.json()
    approved = client.post(
        f"/api/v1/projects/{project['id']}/reviews/{review['id']}/approve", json={}
    )
    assert approved.status_code == 200, approved.text

    # Mutating current rows / switching the pinned version after approval must not
    # leak into the locked read model; the approved snapshot remains the source.
    _replacement_atom, replacement_version_id = _create_published_atom(
        client,
        code="REQ-SCOPE-002-REPLACEMENT",
        statement="替换后的标准说明",
        roles=["替换角色"],
        terminals=["替换端"],
    )
    with Session(engine) as session:
        current = session.get(ProjectRequirement, requirement["id"])
        assert current is not None
        current.description = "锁定后篡改说明"
        current.role = "篡改角色"
        current.terminal = "篡改端"
        current.atom_version_id = replacement_version_id
        session.add(current)
        session.commit()

    detail = client.get(f"/api/v1/projects/{project['id']}")
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["revision_locked"] is True
    row = next(item for item in body["requirements"] if item["id"] == requirement["id"])
    assert row["description"] is None
    assert row["effective_scope"] == {
        "description": STANDARD_STATEMENT,
        "roles": STANDARD_ROLES,
        "terminals": STANDARD_TERMINALS,
    }
    assert row["customer_scope"][0] == STANDARD_STATEMENT
