"""Phase 2 场景一/三 契约测试：估算锚定校准与资产成长查重契约对齐。

每条用例保护一条契约：
- 估算：reference_atoms 透传给 Pi 会话、跨租户与草稿不外泄、纯后端强制 design/frontend=0、
  各岗位工时 0.5h 步进；
- 成长：similar_assets 透传给 Pi 会话、promotion_type 完整回传、similar_atom_code 不编造。
"""

from typing import Any

from app.core.db import engine
from app.models import Atom, AtomVersion, Tenant
from app.services import ai_estimate_service, ai_growth_service
from app.services.search_service_reindex import reindex_atom
from sqlmodel import Session, select

HOURS = {"product": 2, "design": 2, "frontend": 8, "backend": 12, "test": 4}


def _greenfield(client, project_id: str, *, name: str, layer: str | None = None) -> dict:
    payload = {
        "origin": "greenfield",
        "name": name,
        "custom_module_path": "冷链监控 / 异常预警",
        "description": "温度超阈值时向值班人发短信并记录处置过程。",
    }
    if layer:
        payload["layer"] = layer
    resp = client.post(f"/api/v1/projects/{project_id}/requirements", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _project(client, code: str) -> dict:
    resp = client.post(
        "/api/v1/projects", json={"code": code, "name": f"{code} 项目", "industry": "生鲜冷链"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _published_atom(
    client,
    code: str,
    name: str,
    *,
    statement: str,
    estimate: dict | None = None,
    draft_estimate: dict | None = None,
) -> None:
    """造一个已发布资产；给 draft_estimate 时再按线上路径开一个在途草稿版本。

    草稿走真实的 create_version 接口，所以 atom.current_version_id 会指向草稿，
    而 atom.status 仍是 published——这正是曾经把已发布资产误排除的场景。
    """
    published_estimate = estimate or {
        "product": 2,
        "design": 1,
        "frontend": 2,
        "backend": 3,
        "test": 2,
    }
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": name,
            "statement": statement,
            "module_path": "售前/异常预警",
            "scope": {"terminals": ["管理后台"], "roles": ["管理员"]},
            "rules": ["规则一"],
            "estimate": published_estimate,
            "acceptance": [{"scenario": "主流程", "then": "通过", "category": "main"}],
        },
    )
    assert created.status_code == 200, created.text
    atom_id = created.json()["id"]
    version_id = created.json()["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    if draft_estimate is not None:
        draft = client.post(
            f"/api/v1/atoms/{atom_id}/versions",
            json={
                "semver": "1.1.0",
                "statement": "【草稿】尚未发布的改写描述",
                "estimate": draft_estimate,
            },
        )
        assert draft.status_code == 200, draft.text
        assert draft.json()["status"] == "draft"


def _raw_atom(session: Session, *, tenant_id: str, code: str, name: str, status: str) -> Atom:
    """绕过接口直接造行，用来构造「草稿」与「别的租户」这两种接口造不出的数据。"""
    atom = Atom(
        tenant_id=tenant_id, code=code, name=name, status=status, module_path="冷链监控/异常预警"
    )
    session.add(atom)
    session.flush()
    session.add(
        AtomVersion(
            tenant_id=tenant_id,
            atom_id=atom.id,
            semver="1.0.0",
            status="draft" if status == "draft" else "published",
            statement="温度超阈值短信告警",
            scope={},
            content={},
            rules=[],
            exclusions=[],
            estimate={"backend": 3},
            acceptance=[],
            content_hash="h",
        )
    )
    session.commit()
    session.refresh(atom)
    reindex_atom(session, atom.id)
    session.commit()
    return atom


def _capture(monkeypatch, service, name: str, estimate: dict, reason: str = "依据") -> list:
    payloads: list = []

    def _invoke(payload, *args, **kwargs):
        payloads.append(payload)
        return {"ok": True, "model": "test/model", "data": {"estimate": estimate, "reason": reason}}

    monkeypatch.setattr(service, name, _invoke)
    return payloads


def _estimate_url(project_id: str, requirement_id: str) -> str:
    return f"/api/v1/projects/{project_id}/requirements/{requirement_id}/ai-estimate"


def test_estimate_passes_published_atoms_as_reference_anchors(client, monkeypatch):
    """契约：已发布标准功能带着五岗位工时与合计进入 reference_atoms。"""
    _published_atom(
        client, "REQ-ANCHOR-PUB", "温度异常短信告警", statement="温度超阈值时发短信告警"
    )
    project = _project(client, "P-ANCHOR")
    requirement = _greenfield(client, project["id"], name="冷链温度异常短信告警")
    payloads = _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", HOURS)

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text

    anchors = payloads[0]["reference_atoms"]
    anchor = next(item for item in anchors if item["code"] == "REQ-ANCHOR-PUB")
    assert anchor["name"] == "温度异常短信告警"
    assert anchor["module_path"] == "售前/异常预警"
    assert anchor["estimate"] == {
        "product": 2.0,
        "design": 1.0,
        "frontend": 2.0,
        "backend": 3.0,
        "test": 2.0,
    }
    assert anchor["estimate_total"] == 10.0


def test_estimate_anchor_survives_in_flight_draft_version(client, monkeypatch):
    """契约：已发布资产开了在途草稿版本后仍是锚点，且用的是已发布版本的工时。"""
    _published_atom(
        client,
        "REQ-ANCHOR-DRAFTV",
        "温度异常短信告警",
        statement="温度超阈值时发短信告警",
        estimate={"product": 2, "design": 0, "frontend": 0, "backend": 6, "test": 2},
        draft_estimate={"product": 9, "design": 9, "frontend": 9, "backend": 9, "test": 9},
    )
    project = _project(client, "P-ANCHOR-DRAFTV")
    requirement = _greenfield(client, project["id"], name="温度超阈值短信告警")
    payloads = _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", HOURS)

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text

    anchor = next(
        item for item in payloads[0]["reference_atoms"] if item["code"] == "REQ-ANCHOR-DRAFTV"
    )
    # 用的是已发布版本的工时，草稿版本的 9/9/9/9/9 不得混入
    assert anchor["estimate"] == {
        "product": 2.0,
        "design": 0.0,
        "frontend": 0.0,
        "backend": 6.0,
        "test": 2.0,
    }
    assert anchor["estimate_total"] == 10.0


def test_estimate_reference_anchors_exclude_drafts_and_other_tenants(client, monkeypatch):
    """契约：草稿与别的租户的标准功能不会成为锚点，也不会发给模型。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        other = Tenant(code="anchor-other", name="别的租户")
        session.add(other)
        session.commit()
        session.refresh(other)
        _raw_atom(
            session, tenant_id=tenant.id, code="REQ-ANCHOR-DRAFT", name="告警草稿", status="draft"
        )
        _raw_atom(
            session,
            tenant_id=other.id,
            code="REQ-ANCHOR-OTHER",
            name="别家租户的告警",
            status="published",
        )
    project = _project(client, "P-ANCHOR-ISO")
    requirement = _greenfield(client, project["id"], name="温度超阈值短信告警")
    payloads = _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", HOURS)

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text

    codes = [item["code"] for item in payloads[0]["reference_atoms"]]
    assert "REQ-ANCHOR-DRAFT" not in codes
    assert "REQ-ANCHOR-OTHER" not in codes


def test_estimate_backend_only_requirement_zeroes_design_and_frontend(client, monkeypatch):
    """契约：纯后端功能没有页面，设计与前端工时强制为 0。"""
    project = _project(client, "P-BACKEND-ZERO")
    requirement = _greenfield(client, project["id"], name="冷链告警数据同步接口", layer="backend")
    _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", HOURS)

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text

    estimate = resp.json()["estimate"]
    assert estimate["design"] == 0.0
    assert estimate["frontend"] == 0.0
    assert estimate["backend"] == 12.0
    assert resp.json()["estimate_total"] == 18.0


def test_estimate_with_page_keeps_design_and_frontend(client, monkeypatch):
    """契约：有页面的功能不受纯后端校准影响。"""
    project = _project(client, "P-FRONTEND-KEEP")
    requirement = _greenfield(client, project["id"], name="冷链告警页面", layer="both")
    _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", HOURS)

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text
    assert resp.json()["estimate"] == {
        "product": 2.0,
        "design": 2.0,
        "frontend": 8.0,
        "backend": 12.0,
        "test": 4.0,
    }


def test_estimate_snaps_each_role_to_half_hour(client, monkeypatch):
    """契约：模型给出的零碎工时按 0.5 小时步进取整后再落库。"""
    project = _project(client, "P-HALF-HOUR")
    requirement = _greenfield(client, project["id"], name="冷链告警配置页")
    _capture(
        monkeypatch,
        ai_estimate_service,
        "_invoke_estimate",
        {"product": 1.2, "design": 1.3, "frontend": 2.4, "backend": 3.76, "test": 0.24},
    )

    resp = client.post(_estimate_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text

    assert resp.json()["estimate"] == {
        "product": 1.0,
        "design": 1.5,
        "frontend": 2.5,
        "backend": 4.0,
        "test": 0.0,
    }


def test_clean_estimate_rejects_unusable_values():
    """契约：步进校准不放宽输入校验，负数、布尔与字符串仍然丢弃。"""
    assert ai_estimate_service._clean_estimate(
        {"backend": -4, "product": "8", "design": True, "frontend": None, "test": 3}
    ) == {"test": 3.0}


def test_clean_estimate_half_hour_uses_half_up_not_bankers():
    """契约：0.5h 步进用半进位（与全库 ROUND_HALF_UP 一致），不是银行家舍入。

    .25 必须进位到 .5、.75 必须进位到下一个整点；内置 round() 会取偶给出 2.0 / 1.0 / 2.5。
    """
    snapped = ai_estimate_service._clean_estimate(
        {"product": 2.25, "design": 1.25, "frontend": 2.75, "backend": 2.5, "test": 0.25}
    )
    assert snapped == {
        "product": 2.5,
        "design": 1.5,
        "frontend": 3.0,
        "backend": 2.5,
        "test": 0.5,
    }
    # 0.75 的下侧对照：2.24 应落下而不是进位
    assert ai_estimate_service._clean_estimate({"backend": 2.24}) == {"backend": 2.0}


def test_estimate_rejects_missing_role_and_out_of_range_total(client, monkeypatch):
    """契约：缺岗位或合计不在 4~80 小时都打回，不回填工时。"""
    project = _project(client, "P-EST-REJECT")
    requirement = _greenfield(client, project["id"], name="冷链温度异常短信告警")
    for estimate, expected in (
        ({"product": 2, "design": 2, "frontend": 8, "backend": 12}, "测试岗位工时必须是非负数字"),
        ({**HOURS, "backend": 100}, "必须在 4~80 小时之间"),
    ):
        _capture(monkeypatch, ai_estimate_service, "_invoke_estimate", estimate)
        resp = client.post(_estimate_url(project["id"], requirement["id"]))
        assert resp.status_code == 502, resp.text
        assert expected in resp.json()["error"]["message"]


def _draft(monkeypatch, service=ai_growth_service) -> list:
    payloads: list = []

    def _invoke(raw_text, project_id, model, *, similar_assets=None):
        payloads.append({"raw_text": raw_text, "similar_assets": similar_assets})
        return {"ok": True, "model": "test/model", "data": _GROWTH_DATA}

    monkeypatch.setattr(service, "_invoke_agent", _invoke)
    return payloads


_GROWTH_DATA: dict[str, Any] = {
    "code": "REQ-GROWTH-NEW",
    "name": "温度异常短信告警",
    "statement": "温度超阈值时向值班人发短信",
    "module_path": "冷链监控/异常预警",
    "sanitized_text": "温度超阈值时向值班人发短信并记录处置过程。",
    "promotion_type": "standard_feature",
    "estimate": {"product": 2, "backend": 4},
    "confidence": 0.8,
    "reply": "可作为标准功能入库",
    "acceptance": ["温度超阈值后值班人能收到短信"],
    "questions": [],
}


def test_growth_passes_similar_published_assets_to_cli(client, monkeypatch):
    """契约：库里最相近的已发布标准功能作为 similar_assets 传给模型，草稿不传。"""
    _published_atom(client, "REQ-SIM-PUB", "温度异常短信告警", statement="温度超阈值时发短信告警")
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        _raw_atom(
            session, tenant_id=tenant.id, code="REQ-SIM-DRAFT", name="告警草稿", status="draft"
        )
    payloads = _draft(monkeypatch)

    resp = client.post(
        "/api/v1/candidates/draft", json={"raw_text": "温度超阈值时向值班人发短信告警"}
    )
    assert resp.status_code == 200, resp.text

    assets = payloads[0]["similar_assets"]
    assert [asset["code"] for asset in assets] == ["REQ-SIM-PUB"]
    assert assets[0]["name"] == "温度异常短信告警"
    assert assets[0]["statement"] == "温度超阈值时发短信告警"


def test_growth_similar_assets_survive_in_flight_draft_version(client, monkeypatch):
    """契约：已发布资产开了在途草稿版本后仍是相似资产，且用已发布版本的描述。"""
    _published_atom(
        client,
        "REQ-SIM-DRAFTV",
        "温度异常短信告警",
        statement="温度超阈值时发短信告警",
        draft_estimate={"product": 9, "backend": 9},
    )
    payloads = _draft(monkeypatch)

    resp = client.post("/api/v1/candidates/draft", json={"raw_text": "温度超阈值时发短信告警"})
    assert resp.status_code == 200, resp.text

    asset = next(item for item in payloads[0]["similar_assets"] if item["code"] == "REQ-SIM-DRAFTV")
    assert asset["statement"] == "温度超阈值时发短信告警"
    assert "草稿" not in asset["statement"]


def test_growth_returns_every_promotion_type_and_rejects_unknown(client, monkeypatch):
    """契约：六种入库类型都能原样回到候选草案；不认识的取值直接打回，不再悄悄回落。"""
    _published_atom(client, "REQ-TYPE-BASE", "温度异常短信告警", statement="温度超阈值时发短信告警")
    types = (
        "solution_package",
        "standard_feature",
        "feature_variant",
        "business_rule",
        "business_process",
        "customer_private",
    )
    for index, promotion_type in enumerate(types):
        monkeypatch.setattr(
            ai_growth_service,
            "_invoke_agent",
            lambda *args, _type=promotion_type, _i=index, **kwargs: {
                "ok": True,
                "model": "test/model",
                "data": {
                    **_GROWTH_DATA,
                    "code": f"REQ-TYPE-{_i}",
                    "promotion_type": _type,
                    "similar_atom_code": "REQ-TYPE-BASE" if _type == "feature_variant" else "",
                },
            },
        )
        resp = client.post(
            "/api/v1/candidates/draft", json={"raw_text": "温度超阈值时向值班人发短信告警"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["draft"]["promotion_type"] == promotion_type, promotion_type

    monkeypatch.setattr(
        ai_growth_service,
        "_invoke_agent",
        lambda *args, **kwargs: {
            "ok": True,
            "model": "test/model",
            "data": {**_GROWTH_DATA, "code": "REQ-TYPE-X", "promotion_type": "made_up_type"},
        },
    )
    rejected = client.post(
        "/api/v1/candidates/draft", json={"raw_text": "温度超阈值时向值班人发短信告警"}
    )
    assert rejected.status_code == 502
    assert "入库类型必须是" in rejected.json()["error"]["message"]


def test_growth_keeps_matched_similar_code_and_rejects_fabricated_one(client, monkeypatch):
    """契约：变体只认召回清单里真实存在的编码；编造或漏填都打回，不落库。"""
    _published_atom(client, "REQ-SIM-REAL", "温度异常短信告警", statement="温度超阈值时发短信告警")

    def _run(similar_code: str) -> Any:
        monkeypatch.setattr(
            ai_growth_service,
            "_invoke_agent",
            lambda *args, **kwargs: {
                "ok": True,
                "model": "test/model",
                "data": {
                    **_GROWTH_DATA,
                    "promotion_type": "feature_variant",
                    "similar_atom_code": similar_code,
                },
            },
        )
        return client.post(
            "/api/v1/candidates/draft", json={"raw_text": "温度超阈值时向值班人发短信告警"}
        )

    kept = _run("REQ-SIM-REAL")
    assert kept.status_code == 200, kept.text
    assert kept.json()["draft"]["similar_atom_code"] == "REQ-SIM-REAL"

    fabricated = _run("REQ-NOT-IN-LIBRARY")
    assert fabricated.status_code == 502
    assert "严禁编造" in fabricated.json()["error"]["message"]

    missing = _run("")
    assert missing.status_code == 502
    assert "必须填参考清单里的相似标准功能编码" in missing.json()["error"]["message"]


def test_growth_rejects_pii_and_empty_acceptance(client, monkeypatch):
    """契约：草案里残留手机号或没有验收标准都打回，不落库。"""
    for overrides, expected in (
        ({"sanitized_text": "联系人手机号 13800000000，请尽快回电"}, "手机号"),
        ({"acceptance": []}, "验收标准至少 1 条"),
    ):
        monkeypatch.setattr(
            ai_growth_service,
            "_invoke_agent",
            lambda *args, _o=overrides, **kwargs: {
                "ok": True,
                "model": "test/model",
                "data": {**_GROWTH_DATA, **_o},
            },
        )
        resp = client.post(
            "/api/v1/candidates/draft", json={"raw_text": "温度超阈值时向值班人发短信告警"}
        )
        assert resp.status_code == 502, resp.text
        assert expected in resp.json()["error"]["message"]
