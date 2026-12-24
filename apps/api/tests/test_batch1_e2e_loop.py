"""Batch 1 E2E contract tests for the 4-Tab presale deal loop.

Covers:
1. Idempotent L1/L2/L3 cold-start hierarchy seeding (3 solutions + 6 module variants)
2. One-click project bootstrap from an Industry Solution (respecting disabled_atom_codes)
3. Editing project requirement details (description, terminal, acceptance_overrides, 5-role hours)
4. Direct streaming export (docx / xlsx / md x customer / internal) with pure-hours redline
5. Tab 1 assembly candidate adoption without atom_version_id as origin="greenfield"
6. Tab 4 review approval auto-triggering desensitized promotion candidates with ROI (0.32)
"""

from __future__ import annotations

from io import BytesIO

from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    CapabilityTemplate,
    Customer,
    Tenant,
)
from app.services import asset_seed_hierarchy, audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from docx import Document
from openpyxl import load_workbook
from sqlmodel import Session, select

from document_generation_helpers import generate_pair

FORBIDDEN_MONEY_WORDS = ("金额", "单价", "总价", "人民币", "¥", "CNY", "RMB", "报价单")


def _extract_docx_text(raw: bytes) -> str:
    doc = Document(BytesIO(raw))
    chunks = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            chunks.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(chunks)


def _extract_xlsx_text(raw: bytes) -> tuple[list[str], str]:
    wb = load_workbook(BytesIO(raw), data_only=True)
    sheet_names = list(wb.sheetnames)
    chunks: list[str] = []
    for name in sheet_names:
        ws = wb[name]
        for row in ws.iter_rows(values_only=True):
            chunks.append(" | ".join("" if v is None else str(v) for v in row))
    return sheet_names, "\n".join(chunks)


def _assert_no_money_words(text: str, label: str) -> None:
    for word in FORBIDDEN_MONEY_WORDS:
        assert word not in text, f"Forbidden monetary term {word!r} leaked into {label}"


def _ok(response):
    assert response.status_code == 200, response.text
    return response


def _assert_batch_exports(client, project_id):
    captured = generate_pair(client, project_id)
    for audience in ("customer", "internal"):
        # DOCX
        docx_resp = client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "docx", "audience": audience},
        )
        assert docx_resp.status_code == 200, docx_resp.text
        assert docx_resp.content[:4] == b"PK\x03\x04"
        assert "filename*=UTF-8''" in docx_resp.headers["content-disposition"]
        docx_text = _extract_docx_text(docx_resp.content)
        _assert_no_money_words(docx_text, f"docx/{audience}")
        assert "商品列表与详情展示" in docx_text
        assert "库存余量与缩略图在 300ms 内同步更新" in docx_text
        assert any(
            c["scenario"] == "切换多规格 SKU 实时刷新库存" for c in captured[audience]["acceptance"]
        )
        assert ("商品已配置 3 种包装规格" in docx_text) == (audience == "internal")
        if audience == "customer":
            assert "五岗位工时明细" not in docx_text
        else:
            assert "五岗位工时明细" in docx_text
            assert "8 需求追踪" in docx_text

        # XLSX
        xlsx_resp = client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "xlsx", "audience": audience},
        )
        assert xlsx_resp.status_code == 200, xlsx_resp.text
        assert xlsx_resp.content[:4] == b"PK\x03\x04"
        assert "filename*=UTF-8''" in xlsx_resp.headers["content-disposition"]
        sheet_names, xlsx_text = _extract_xlsx_text(xlsx_resp.content)
        _assert_no_money_words(xlsx_text, f"xlsx/{audience}")
        assert "分级功能清单" in sheet_names
        if audience == "customer":
            assert "五岗位工时拆分" not in sheet_names
        else:
            assert "五岗位工时拆分" in sheet_names
            assert "待确认问题" in sheet_names

        # Markdown
        md_resp = client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "md", "audience": audience},
        )
        assert md_resp.status_code == 200, md_resp.text
        assert "filename*=UTF-8''" in md_resp.headers["content-disposition"]
        md_text = md_resp.content.decode("utf-8")
        _assert_no_money_words(md_text, f"md/{audience}")
        assert "## 4 功能需求" in md_text and "## 7 验收标准" in md_text
        preview = client.get(
            f"/api/v1/projects/{project_id}/export/preview", params={"audience": audience}
        )
        assert md_text == preview.json()["views"]["document"]["copy_text"]
        if audience == "customer":
            assert "五岗位工时明细" not in md_text
        else:
            assert "五岗位工时明细" in md_text
            assert "8 需求追踪" in md_text


def _assert_batch_candidate(client, project_id):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        template = CapabilityTemplate(
            tenant_id=tenant.id,
            code="CAP-CUSTOM-SYNC",
            name="第三方冷链设备接入",
            action_key="sync",
            category="integration",
            status="active",
            version="1.0.0",
            module_path="定制集成/设备接入",
            config_schema={"type": "object", "properties": {"object": {"type": "string"}}},
            acceptance_template=[{"scenario": "设备数据定时同步成功", "category": "main"}],
            estimate_model={"product": 2, "design": 2, "frontend": 4, "backend": 10, "test": 4},
        )
        session.add(template)
        session.flush()
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project_id,
            actor_id="admin",
            input_text=(
                "星河鲜果集团希望对接门店智能电子秤，联系人 13912345678，邮箱 ops@xinghe.cn。"
            ),
            intent={"action": "sync", "object": "智能电子秤", "terminal": "门店收银端"},
            status="review_required",
        )
        session.add(run)
        session.flush()
        asm_candidate = AgentAssemblyCandidate(
            tenant_id=tenant.id,
            run_id=run.id,
            template_id=template.id,
            template_version="1.0.0",
            atom_id=None,
            atom_version_id=None,
            object_type="智能电子秤",
            object_label="智能电子秤",
            proposed_config={"object": "智能电子秤"},
            missing_slots=["atom_instance"],
            status="review_required",
        )
        session.add(asm_candidate)
        session.commit()
        asm_candidate_id = asm_candidate.id

    adopt_resp = client.post(
        f"/api/v1/agent/candidates/{asm_candidate_id}/review",
        json={"decision": "approve", "name": "星河鲜果智能电子秤称重同步"},
    )
    assert adopt_resp.status_code == 200, adopt_resp.text
    adopted = adopt_resp.json()
    assert (
        adopted["candidate"]["status"] == "approved"
        and adopted["requirement"]["origin"] == "greenfield"
        and adopted["requirement"]["atom_version_id"] is None
        and adopted["requirement"]["code"].startswith("GF-")
    )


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


def _assert_batch_promotion(client, project_id):
    _pass_closure(project_id)
    submit_resp = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        json={"comment": "提交 B2C 方案及电子秤共创项评审"},
    )
    assert submit_resp.status_code == 200, submit_resp.text
    review = submit_resp.json()

    approve_resp = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve",
        json={"comment": "工时核定通过"},
    )
    assert approve_resp.status_code == 200, approve_resp.text
    approved = approve_resp.json()
    assert approved["status"] == "approved" and approved["promotion_candidates_created"] >= 1

    cand_resp = client.get(
        "/api/v1/candidates",
        params={"review_status": "pending", "project_id": project_id},
    )
    assert cand_resp.status_code == 200, cand_resp.text
    cand_items = cand_resp.json()["items"]
    assert len(cand_items) == approved["promotion_candidates_created"]
    promo = cand_items[0]
    assert (
        promo["review_status"] == "pending"
        and promo["promotion_type"] == "standard_feature"
        and "星河鲜果集团" not in promo["statement"]
        and "星河鲜果" not in promo["draft"]["name"]
        and "13912345678" not in promo["statement"]
        and "ops@xinghe.cn" not in promo["statement"]
    )
    roi = promo["roi"]
    assert (
        roi is not None
        and roi["reuse_factor"] == 0.32
        and roi["original_hours"] == 22.0
        and roi["reuse_hours"] == 7.04
        and roi["saved_hours"] == 14.96
        and roi["saved_days"] == 1.87
        and roi["efficiency_pct"] == 68.0
    )

    _ok(client.post(f"/api/v1/projects/{project_id}/reviews/{review['id']}/revision"))
    submit2 = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        json={"comment": "二版锁版"},
    )
    assert submit2.status_code == 200, submit2.text
    approve2 = client.post(
        f"/api/v1/projects/{project_id}/reviews/{submit2.json()['id']}/approve",
        json={"comment": "二版批准"},
    )
    assert approve2.status_code == 200 and approve2.json()["promotion_candidates_created"] == 0


def test_batch1_presale_deal_loop_e2e(client):
    """Contract: full 4-Tab presale loop from solution seed to promotion candidate."""
    # 1. Idempotent cold-start seeding of 3 Industry Solutions + 6 Module Variants
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        first_seed = asset_seed_hierarchy.seed_asset_hierarchy(session, tenant.id)
        second_seed = asset_seed_hierarchy.seed_asset_hierarchy(session, tenant.id)

    assert (
        first_seed["solutions_created"] == 3
        and first_seed["module_variants_created"] == 6
        and second_seed["solutions_created"] == 0
        and second_seed["module_variants_created"] == 0
        and second_seed["atoms_created"] == 0
        and second_seed["solution_ids"] == first_seed["solution_ids"]
    )

    solutions_resp = _ok(client.get("/api/v1/industry-solutions"))
    solutions = solutions_resp.json()
    assert len(solutions) == 3
    names = {item["name"] for item in solutions}
    assert names == {
        "标准 B2C 电商小程序",
        "生鲜冷链 B2B 配送平台",
        "企业内部审批与协同平台",
    }

    b2c_sol = next(item for item in solutions if item["code"] == "SOL-B2C-ECOM")
    assert (
        b2c_sol["module_count"] == 2
        and "REQ-EC-DIST" in b2c_sol["disabled_atom_codes"]
        and len(b2c_sol["rule_ids"]) >= 1
        and len(b2c_sol["flow_ids"]) >= 1
    )

    # Create a customer so we can verify desensitization during Tab 4 promotion
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        customer = Customer(
            tenant_id=tenant.id,
            name="星河鲜果集团",
            aliases=["星河鲜果"],
            industry="零售电商",
        )
        session.add(customer)
        session.commit()
        session.refresh(customer)
        customer_id = customer.id

    # 2. One-click project bootstrap from Industry Solution (deducting disabled_atom_codes)
    created_resp = client.post(
        "/api/v1/projects/from-solution",
        json={
            "solution_id": b2c_sol["id"],
            "code": "PRJ-B2C-001",
            "name": "星河鲜果小程序商城项目",
            "customer_id": customer_id,
            "region": "华东",
            "initial_brief": "基于标准 B2C 电商小程序快速起盘，一期不含分销裂变。",
        },
    )
    assert created_resp.status_code == 200, created_resp.text
    project = created_resp.json()
    project_id = project["id"]
    assert (
        project["requirement_count"] == b2c_sol["active_item_count"]
        and project["total_hours"] == b2c_sol["total_hours"]
    )
    memory = client.get(f"/api/v1/projects/{project_id}/memory")
    assert memory.status_code == 200, memory.text
    memory_items = memory.json()["items"]
    assert len(memory_items) == 1
    # 2.0 起项目档案记忆包含名称/行业/技术栈/业务描述完整五要素。
    assert memory_items[0]["content"] == (
        "项目名称：星河鲜果小程序商城项目\n"
        "所属行业：零售电商\n"
        "技术栈：backend + frontend\n"
        "业务描述：基于标准 B2C 电商小程序快速起盘，一期不含分销裂变。"
    )
    req_codes = {row["code"] for row in project["requirements"]}
    assert "REQ-EC-DIST" not in req_codes and "REQ-EC-GOODS" in req_codes
    for row in project["requirements"]:
        assert row["origin"] == "reuse"
        assert " / " in (row["custom_module_path"] or "")

    # 3. Edit requirement (description, terminal, acceptance_overrides, 5-role hours)
    target_req = next(row for row in project["requirements"] if row["code"] == "REQ-EC-GOODS")
    old_total = project["total_hours"]
    old_req_hours = target_req["estimate_total"]
    new_estimate = {"product": 6, "design": 8, "frontend": 16, "backend": 14, "test": 8}  # 52h
    patch_resp = client.patch(
        f"/api/v1/projects/{project_id}/requirements/{target_req['id']}",
        json={
            "description": "支持商品多规格 SKU 展示、图文详情与门店实时库存联动。",
            "terminal": "微信小程序 / H5",
            "acceptance_overrides": [
                {
                    "scenario": "切换多规格 SKU 实时刷新库存",
                    "given": "商品已配置 3 种包装规格",
                    "when": "买家在详情页切换规格",
                    "then": "库存余量与缩略图在 300ms 内同步更新",
                    "category": "main",
                }
            ],
            "estimate": new_estimate,
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    patched = patch_resp.json()
    assert patched["terminal"] == "微信小程序 / H5" and patched["estimate"]["backend"] == 14.0

    updated_project = client.get(f"/api/v1/projects/{project_id}").json()
    expected_total = round(old_total - old_req_hours + 52.0, 2)
    assert updated_project["total_hours"] == expected_total

    _assert_batch_exports(client, project_id)
    _assert_batch_candidate(client, project_id)
    _assert_batch_promotion(client, project_id)
