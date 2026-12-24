from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import Tenant
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from sqlalchemy import event
from sqlmodel import Session, select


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


def _atom(code: str, name: str, module: str) -> dict:
    return {
        "code": code,
        "name": name,
        "statement": f"{name}的完整需求描述。",
        "module_path": module,
        "scope": {"terminals": ["管理后台"], "roles": ["运营"]},
        "rules": ["规则一"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        "acceptance": [{"scenario": f"{name}主流程", "then": "成功", "category": "main"}],
    }


def _create_published(client, code: str, name: str, module: str = "测试/工作台"):
    created = client.post("/api/v1/atoms", json=_atom(code, name, module))
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return atom, version_id


def test_project_list_summary_and_detail_share_read_model(client):
    atom, version_id = _create_published(client, "REQ-WS-ORDER", "订单查询", "订单/履约")
    second_atom, second_version_id = _create_published(
        client, "REQ-WS-EXPORT", "报表导出", "报表/导出"
    )

    project_response = client.post(
        "/api/v1/projects",
        json={
            "code": "P-WS-001",
            "name": "工作台读取验证",
            "industry": "电商",
            "region": "杭州",
        },
    )
    assert project_response.status_code == 200, project_response.text
    project = project_response.json()

    first = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-WS-001", "atom_version_id": version_id, "terminal": "管理后台"},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-WS-002", "atom_version_id": second_version_id},
    )
    assert second.status_code == 200, second.text

    removed = client.delete(f"/api/v1/projects/{project['id']}/requirements/{second.json()['id']}")
    assert removed.status_code == 200, removed.text

    listing = client.get("/api/v1/projects")
    assert listing.status_code == 200, listing.text
    row = next(item for item in listing.json()["items"] if item["id"] == project["id"])
    assert row["code"] == "P-WS-001"
    assert row["industry"] == "电商"
    assert row["region"] == "杭州"
    assert row["owner_name"] == "系统管理员"
    assert row["requirement_count"] == 2
    assert row["included_count"] == 1
    assert row["total_hours"] == 5.0
    assert row["updated_at"]

    detail = client.get(f"/api/v1/projects/{project['id']}")
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["customer_name"] is None
    assert body["owner_name"] == "系统管理员"
    assert body["requirement_count"] == 2
    assert body["included_count"] == 1
    assert body["total_hours"] == 5.0
    assert body["totals"] == {
        "product": 1.0,
        "design": 0.0,
        "frontend": 1.0,
        "backend": 2.0,
        "test": 1.0,
    }
    included = [item for item in body["requirements"] if item["status"] == "included"]
    assert len(included) == 1
    assert included[0]["atom_code"] == atom["code"]
    assert included[0]["module_path"] == "订单/履约"


def test_approved_page_query_count_and_latest_revision(client, record_property):
    _, version_id = _create_published(client, "REQ-PAGE", "订单查询")
    # 循环必然执行 20 次，下面保留最后一次迭代的值；先置空仅为类型标注需要。
    project_id = project_url = requirement_id = review_url = ""
    for number in range(20):
        project = client.post("/api/v1/projects", json={"code": f"P-PAGE-{number}", "name": "分页"})
        assert project.status_code == 200, project.text
        project_id = project.json()["id"]
        project_url = f"/api/v1/projects/{project_id}"
        requirement = client.post(
            f"{project_url}/requirements", json={"code": "R-01", "atom_version_id": version_id}
        )
        assert requirement.status_code == 200, requirement.text
        requirement_id = requirement.json()["id"]
        _pass_closure(project_id)
        review = client.post(f"{project_url}/reviews", json={})
        assert review.status_code == 200, review.text
        review_url = f"{project_url}/reviews/{review.json()['id']}"
        approved = client.post(
            f"{review_url}/approve",
            json={
                "adjustments": [
                    {
                        "requirement_id": requirement_id,
                        "reason": "核定后端工时",
                        "estimate": {"backend": 12},
                    }
                ]
            },
        )
        assert approved.status_code == 200, approved.text

    statements = []

    def count_sql(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    query_counts = []
    event.listen(engine, "before_cursor_execute", count_sql)
    try:
        for limit in (1, 5, 20):
            statements.clear()
            page = client.get("/api/v1/projects", params={"limit": limit})
            assert page.status_code == 200, page.text
            items = page.json()["items"]
            assert len(items) == limit and page.json()["total"] == 20
            assert {item["total_hours"] for item in items} == {15}
            assert all(item["requirement_count"] == item["included_count"] == 1 for item in items)
            query_counts.append(len(statements))
            record_property(f"sql_limit_{limit}", len(statements))
    finally:
        event.remove(engine, "before_cursor_execute", count_sql)
    assert query_counts[0] == query_counts[1] == query_counts[2]

    assert client.post(f"{review_url}/revision").status_code == 200
    changed = client.patch(
        f"{project_url}/requirements/{requirement_id}", json={"variant_config": {}}
    )
    assert changed.status_code == 200, changed.text
    _pass_closure(project_id)
    # 项目阶段已统一为规范枚举：修订中=scoping、待工时评审=review（旧值 revising/pending_review）
    for expected_stage in ("scoping", "review"):
        listing = client.get("/api/v1/projects").json()["items"]
        latest = next(item for item in listing if item["id"] == project_id)
        assert latest["stage"] == expected_stage and latest["total_hours"] == 5
        assert {item["total_hours"] for item in listing if item["id"] != project_id} == {15}
        if expected_stage == "scoping":
            assert client.post(f"{project_url}/reviews", json={}).status_code == 200
