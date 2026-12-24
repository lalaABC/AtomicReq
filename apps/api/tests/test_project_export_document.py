"""Contract tests for the three-granularity project scope document projection.

The test intentionally unzips the real DOCX produced by the download endpoint
instead of trusting python-docx round-trip, and asserts:

1. mindmap / list / document views expose deliberately different detail levels;
2. the Word preview projection is the exact text rendered into the DOCX;
3. customer and internal audiences keep their information boundary;
4. a missing-facts requirement produces a prompt rather than invented content.
"""

from __future__ import annotations

import json
import zipfile
from io import BytesIO
from xml.etree import ElementTree

from app.core.actor import ROLE_ADMIN, Actor, resolve_user_rbac
from app.core.config import settings
from app.core.db import engine
from app.models import (
    Atom,
    AtomVersion,
    BusinessProcess,
    BusinessProcessStep,
    BusinessProcessVersion,
    BusinessRule,
    BusinessRuleVersion,
    Project,
    ProjectRequirement,
    Tenant,
)
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from app.services.project_document import build_export_context, build_scope_views
from sqlmodel import Session, select

from document_generation_helpers import generate_pair

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _admin(session: Session):
    from app.models import AppUser

    return session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()


def _docx_text(raw: bytes) -> str:
    """Unzip the real OOXML package and read every w:t run."""
    assert raw[:4] == b"PK\x03\x04" and zipfile.is_zipfile(BytesIO(raw))
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        names = set(archive.namelist())
        assert "[Content_Types].xml" in names
        assert "word/document.xml" in names
        assert "word/_rels/document.xml.rels" in names
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    chunks = [node.text for node in root.iter(f"{WORD_NS}t") if node.text and node.text.strip()]
    return "\n".join(chunks)


def _block_texts(view: dict) -> list[str]:
    texts: list[str] = []
    for section in view.get("sections", []):
        texts.append(section["title"])
        for block in section.get("blocks", []):
            if block["type"] in {"heading", "paragraph"}:
                texts.append(block["text"])
            elif block["type"] == "bullets":
                texts.extend(block["items"])
            elif block["type"] == "table":
                texts.extend(block["headers"])
                for row in block["rows"]:
                    texts.extend(str(cell) for cell in row)
    return [text.strip() for text in texts if str(text).strip()]


def _assert_preview_matches_docx(preview: dict, docx_text: str) -> None:
    for text in _block_texts(preview["views"]["document"]):
        assert text in docx_text, f"Preview text missing from DOCX: {text!r}"


def _add_flush(session: Session, obj):
    session.add(obj)
    session.flush()


def _seed_project(session: Session) -> tuple[str, str, str]:
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
    admin = _admin(session)

    atom = Atom(
        tenant_id=tenant.id,
        code="ATM-TEMP-001",
        name="冷链多温层拣货",
        module_path="冷链履约/温层拣货",
        status="published",
        reuse_scope="generic",
    )
    _add_flush(session, atom)
    version = AtomVersion(
        tenant_id=tenant.id,
        atom_id=atom.id,
        semver="1.0.0",
        status="published",
        statement="支持门店按温层拆分拣货任务，并校验各温层库存与效期。",
        scope={
            "roles": ["门店店员", "仓储主管"],
            "terminals": ["微信小程序", "PC 管理后台"],
        },
        content={
            "scenarios": ["门店按温层拆单拣货"],
            "inputs": ["拣货任务单", "温层库存快照"],
            "outputs": ["温层拣货明细", "缺货替代建议"],
        },
        rules=["临期商品不得进入正常拣货波次"],
        exclusions=["不含承运商运费结算"],
        acceptance=[
            {
                "scenario": "按温层拆单拣货",
                "given": "门店存在常温、冷藏、冷冻三个温层库存",
                "when": "店员提交按温层拣货",
                "then": "系统生成三张温层拣货单并锁定对应库存",
                "category": "main",
            },
            {
                "scenario": "临时缺货推荐替代品",
                "given": "拣货时冷藏层库存不足",
                "when": "店员确认缺货",
                "then": "系统按同温层同规格推荐替代品并保留原任务记录",
                "category": "exception",
            },
        ],
        estimate={"product": 6, "design": 4, "frontend": 12, "backend": 16, "test": 8},
        content_hash="atom-hash",
    )
    _add_flush(session, version)
    atom.current_version_id = version.id
    session.add(atom)

    rule = BusinessRule(
        tenant_id=tenant.id,
        code="RULE-TEMP-001",
        name="临期商品拣货限制",
        rule_type="validation",
        status="active",
        scope="universal",
    )
    _add_flush(session, rule)
    rule_version = BusinessRuleVersion(
        tenant_id=tenant.id,
        rule_id=rule.id,
        semver="1.0.0",
        status="published",
        statement="距保质期不足 7 天的商品不得进入正常拣货波次，需转入临期处理区。",
        severity="blocking",
        content_hash="rule-hash",
    )
    _add_flush(session, rule_version)
    rule.current_version_id = rule_version.id
    session.add(rule)

    other_tenant = Tenant(code="other-tenant", name="其他租户")
    _add_flush(session, other_tenant)
    other_rule = BusinessRule(
        tenant_id=other_tenant.id,
        code="RULE-OTHER-TENANT",
        name="其他租户规则",
        rule_type="validation",
        status="active",
        scope="universal",
    )
    _add_flush(session, other_rule)
    other_rule_version = BusinessRuleVersion(
        tenant_id=other_tenant.id,
        rule_id=other_rule.id,
        semver="1.0.0",
        status="published",
        statement="其他租户的规则不得出现在本项目导出中",
        severity="blocking",
        content_hash="other-rule-hash",
    )
    _add_flush(session, other_rule_version)
    other_rule.current_version_id = other_rule_version.id
    session.add(other_rule)

    other_process = BusinessProcess(
        tenant_id=other_tenant.id,
        code="PROC-OTHER-TENANT",
        name="其他租户流程",
        status="active",
        description="其他租户流程描述不得出现",
    )
    _add_flush(session, other_process)
    other_process_version = BusinessProcessVersion(
        tenant_id=other_tenant.id,
        process_id=other_process.id,
        semver="1.0.0",
        status="published",
        description="其他租户流程正文",
        content_hash="other-process-hash",
    )
    _add_flush(session, other_process_version)
    other_process.current_version_id = other_process_version.id
    session.add(other_process)
    session.add(
        BusinessProcessStep(
            tenant_id=other_tenant.id,
            process_version_id=other_process_version.id,
            seq=1,
            step_key="other_tenant_step",
            step_type="approval",
            role="其他租户角色",
            condition="其他租户条件",
        )
    )

    process = BusinessProcess(
        tenant_id=tenant.id,
        code="PROC-TEMP-001",
        name="温层拣货异常升级",
        status="active",
        scope="universal",
        description="门店拣货缺货时由店员发起，仓储主管复核后进入替代品处理。",
    )
    _add_flush(session, process)
    process_version = BusinessProcessVersion(
        tenant_id=tenant.id,
        process_id=process.id,
        semver="1.0.0",
        status="published",
        description="缺货异常的两级人工确认流程",
        sla_policy="仓储主管需在 30 分钟内响应",
        content_hash="process-hash",
    )
    _add_flush(session, process_version)
    process.current_version_id = process_version.id
    session.add(process)
    session.add_all(
        [
            BusinessProcessStep(
                tenant_id=tenant.id,
                process_version_id=process_version.id,
                seq=1,
                step_key="report_shortage",
                step_type="requirement",
                role="门店店员",
                terminal="微信小程序",
                condition="冷藏层拣货库存不足",
                inputs={"task": "拣货任务单"},
                outputs={"record": "缺货记录"},
                next_step_key="review_shortage",
            ),
            BusinessProcessStep(
                tenant_id=tenant.id,
                process_version_id=process_version.id,
                seq=2,
                step_key="review_shortage",
                step_type="approval",
                role="仓储主管",
                terminal="PC 管理后台",
                condition="缺货记录已提交",
                inputs={"record": "缺货记录"},
                outputs={"decision": "替代或补货结论"},
                reject_branch="report_shortage",
            ),
        ]
    )

    hijack_rule = BusinessRule(
        tenant_id=tenant.id,
        code="RULE-CROSS-POINTER",
        name="跨租户指针规则",
        rule_type="validation",
        status="active",
        current_version_id=other_rule_version.id,
    )
    hijack_process = BusinessProcess(
        tenant_id=tenant.id,
        code="PROC-CROSS-POINTER",
        name="跨租户指针流程",
        status="active",
        current_version_id=other_process_version.id,
    )
    session.add_all([hijack_rule, hijack_process])
    session.flush()

    project = Project(
        tenant_id=tenant.id,
        code="PRJ-EXPORT-DOC-001",
        name="星河冷链门店拣货项目",
        industry="生鲜零售",
        region="华东",
        endpoints=["微信小程序", "PC 管理后台"],
        owner_id=admin.id,
        created_by=admin.id,
        stage="scoping",
    )
    _add_flush(session, project)

    requirement = ProjectRequirement(
        tenant_id=tenant.id,
        project_id=project.id,
        code="REQ-TEMP-001",
        name="冷链多温层拣货",
        atom_version_id=version.id,
        origin="reuse",
        custom_module_path="冷链履约/温层拣货",
        description=(
            "门店按常温、冷藏、冷冻三个温层拆分拣货任务，支持缺货替代建议、"
            "临期商品拦截与温层库存实时校验，确保拣货单与库存占用一致。"
        ),
        status="included",
        priority="P0",
        role="门店店员",
        terminal="微信小程序",
        project_rules=[
            {
                "kind": "agent_assembly_confirmation",
                "fields": [{"label": "门店编码"}],
                "permissions": ["inventory:read"],
                "rules": ["缺货时必须保留原拣货任务记录"],
                "constraints": ["单个拣货单最多包含 200 行商品"],
                "original_text": "客户内部原话，不应出现在客户交付版",
            },
            {"rule_id": rule.id},
            {"rule_id": hijack_rule.id},
            {"code": "RULE-OTHER-TENANT"},
        ],
        exclusions=[{"description": "不含承运商运费结算"}, "不含冷链硬件采购"],
        acceptance_overrides=[
            {
                "scenario": "多温层拣货单生成",
                "given": "门店三个温层均有可用库存",
                "when": "店员提交整单拣货",
                "then": "系统按温层生成拣货单并锁定库存",
                "category": "main",
            },
            {
                "scenario": "临期商品被拦截",
                "given": "商品距保质期不足 7 天",
                "when": "店员扫描该商品",
                "then": "系统提示转入临期处理区且不计入正常波次",
                "category": "exception",
            },
        ],
        process_refs=[
            {"process_id": process.id},
            {"process_id": hijack_process.id},
        ],
        estimate={"product": 6, "design": 4, "frontend": 12, "backend": 16, "test": 8},
    )
    minimal = ProjectRequirement(
        tenant_id=tenant.id,
        project_id=project.id,
        code="REQ-TEMP-002",
        name="温层库存看板",
        origin="greenfield",
        custom_module_path="冷链履约/库存看板",
        status="included",
        priority="P1",
        estimate={"product": 2, "design": 2, "frontend": 4, "backend": 4, "test": 2},
    )
    excluded = ProjectRequirement(
        tenant_id=tenant.id,
        project_id=project.id,
        code="REQ-TEMP-003",
        name="会员积分商城",
        origin="greenfield",
        custom_module_path="会员运营/积分商城",
        description="本期不纳入，二期再评估积分兑换与商城履约。",
        status="excluded",
        priority="P2",
        estimate={"product": 2, "design": 2, "frontend": 4, "backend": 4, "test": 2},
    )
    session.add_all([requirement, minimal, excluded])
    session.commit()
    return project.id, requirement.id, minimal.id


def _assert_document_downloads(client, project_id, internal, customer):
    for audience, preview in (("internal", internal), ("customer", customer)):
        response = client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "docx", "audience": audience},
        )
        assert response.status_code == 200, response.text
        markdown = client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "md", "audience": audience},
        )
        assert markdown.status_code == 200
        assert markdown.content.decode() == preview["views"]["document"]["copy_text"]
        docx_text = _docx_text(response.content)
        _assert_preview_matches_docx(preview, docx_text)
        assert "4 功能需求" in docx_text and "7 验收标准" in docx_text
        assert "距保质期不足 7 天的商品不得进入正常拣货波次" in docx_text
        assert "门店按常温、冷藏、冷冻三个温层拆分拣货任务" in docx_text
        assert "系统按温层生成拣货单并锁定库存" in docx_text
        # 对外 PRD 不展示工作量，只有内部评审版带工时核算。
        assert ("总工时" in docx_text and "60.00" in docx_text) == (audience == "internal")
        for value in ("五岗位工时明细", "ATM-TEMP-001", "门店三个温层均有可用库存", "46.00"):
            assert (value in docx_text) == (audience == "internal")


def _assert_minimal_document(internal_views, internal, minimal_id):
    minimal_item = next(item for item in internal_views["list"] if item["id"] == minimal_id)
    assert minimal_item["brief"] == ""
    minimal_doc = internal["views"]["document"]["copy_text"]
    assert "温层库存看板" in minimal_doc
    assert "功能范围待明确" in minimal_doc
    assert "未录入结构化验收标准" in minimal_doc
    assert "TBD-" in minimal_doc


def _assert_repeat_document(client, project_id):
    repeat = client.get(
        f"/api/v1/projects/{project_id}/export",
        params={"format": "docx", "audience": "internal"},
    )
    assert repeat.status_code == 200 and _docx_text(repeat.content) == _docx_text(
        client.get(
            f"/api/v1/projects/{project_id}/export",
            params={"format": "docx", "audience": "internal"},
        ).content
    )


def _assert_locked_document(client, project_id, requirement_id):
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
    submit = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        json={"comment": "提交锁版验证"},
    )

    assert submit.status_code == 200, submit.text
    review = submit.json()
    approve = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve",
        json={"comment": "批准锁版验证"},
    )
    assert approve.status_code == 200, approve.text
    with Session(engine) as session:
        requirement = session.get(ProjectRequirement, requirement_id)
        assert requirement is not None
        requirement.description = "批准后修改的内容不应进入锁版导出"
        session.add(requirement)
        session.commit()
    captured = generate_pair(client, project_id, expected="stale")
    assert captured["internal"]["project"]["status"] == "已批准锁版快照"
    locked = client.get(
        f"/api/v1/projects/{project_id}/export",
        params={"format": "docx", "audience": "internal"},
    )
    assert locked.status_code == 200, locked.text
    locked_text = _docx_text(locked.content)
    assert (
        "批准后修改的内容不应进入锁版导出" not in locked_text
        and "门店按常温、冷藏、冷冻三个温层拆分拣货任务" in locked_text
    )


def _preview(client, project_id, audience):
    response = client.get(
        f"/api/v1/projects/{project_id}/export/preview",
        params={"audience": audience},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _check_writing_evidence(captured, internal, customer):
    # 把流程与引用边界验在写作输入上。具体行文由 AI 决定。
    internal_copy = internal["views"]["document"]["copy_text"]
    customer_copy = customer["views"]["document"]["copy_text"]
    for audience, text in (("internal", internal_copy), ("customer", customer_copy)):
        source = captured[audience]
        main = next(row for row in source["requirements"] if row["name"] == "冷链多温层拣货")
        assert "微信小程序" in main["terminals"] and "门店店员" in main["roles"]
        assert "单个拣货单最多包含 200 行商品" in main["confirmed_constraints"]
        assert "不含承运商运费结算" in main["exclusions"]
        process = next(flow for flow in main["processes"] if flow["name"] == "温层拣货异常升级")
        first, second = process["steps"]
        assert second["role"] == "仓储主管" and second["terminal"] == "PC 管理后台"
        assert first["next"] == ("review_shortage" if audience == "internal" else "第2步")
        assert second["reject"] == ("report_shortage" if audience == "internal" else "第1步")
        assert len(main["acceptance_ids"]) == 2
        assert "距保质期不足 7 天的商品不得进入正常拣货波次" in text
        assert "系统按温层生成拣货单并锁定库存" in text
        assert "不含承运商运费结算" in text
        assert "74.00" not in text
        serialized = json.dumps(source, ensure_ascii=False) + text
        for term in (
            "客户内部原话，不应出现在客户交付版",
            "其他租户的规则不得出现在本项目导出中",
            "其他租户流程正文",
            "其他租户角色",
            "其他租户条件",
            "RULE-OTHER-TENANT",
        ):
            assert term not in serialized
    assert "门店编码" in internal_copy and "inventory:read" in internal_copy
    assert "多温层拣货单生成" in internal_copy and "门店三个温层均有可用库存" in internal_copy
    assert "ATM-TEMP-001" in internal_copy and "1.0.0" in internal_copy
    assert "五岗位工时明细" in internal_copy
    internal_sections = {
        section["id"]: section for section in internal["views"]["document"]["sections"]
    }
    scope_only = json.dumps({"sections": [internal_sections["scope"]]}, ensure_ascii=False)
    excluded_only = json.dumps({"sections": [internal_sections["excluded"]]}, ensure_ascii=False)
    hours_only = json.dumps({"sections": [internal_sections["appendix"]]}, ensure_ascii=False)
    assert (
        "会员积分商城" not in scope_only
        and "会员积分商城" in excluded_only
        and "REQ-TEMP-003" not in hours_only
        and "74.00" not in hours_only
        and "REQ-TEMP-002" in internal_copy
        and "未指定业务角色" in internal_copy
        and "未录入结构化验收标准" in internal_copy
    )

    assert "客户交付版" in customer_copy
    for term in (
        "门店三个温层均有可用库存",
        "店员提交整单拣货",
        "report_shortage",
        "review_shortage",
        "五岗位工时明细",
        "ATM-TEMP-001",
        "RULE-TEMP-001",
        "PROC-TEMP-001",
        "内部权限",
        "inventory:read",
        "未录入结构化验收标准",
    ):
        assert term not in customer_copy and term not in json.dumps(
            captured["customer"], ensure_ascii=False
        )


def test_scope_document_three_granularities_and_audience_boundary(client):
    with Session(engine) as session:
        project_id, requirement_id, minimal_id = _seed_project(session)
        admin = _admin(session)
        roles, data_scope, permissions = resolve_user_rbac(session, admin)
        actor = Actor(
            user_id=admin.id,
            tenant_id=admin.tenant_id,
            role=admin.role,
            roles=roles,
            data_scope=data_scope,
            permissions=permissions,
        )
        internal_views = build_scope_views(
            build_export_context(session, actor, project_id, "internal"),
            "internal",
        )
        customer_views = build_scope_views(
            build_export_context(session, actor, project_id, "customer"),
            "customer",
        )

    captured = generate_pair(client, project_id)
    internal = _preview(client, project_id, "internal")
    customer = _preview(client, project_id, "customer")
    assert (
        internal["project"]["included_count"] == 2
        and internal["project"]["excluded_count"] == 1
        and internal["project"]["total_hours"] == 60.0
    )

    # 1. Mindmap view: only module / group / feature names and aggregate counts.
    mindmap = internal_views["mindmap"]
    assert (
        mindmap["label"] == "星河冷链门店拣货项目"
        and mindmap["count"] == 2
        and [module["label"] for module in mindmap["children"]] == ["冷链履约"]
        and mindmap["children"][0]["count"] == 2
        and [group["label"] for group in mindmap["children"][0]["children"]]
        == [
            "温层拣货",
            "库存看板",
        ]
    )
    feature_labels = [
        feature["label"]
        for group in mindmap["children"][0]["children"]
        for feature in group["children"]
    ]
    assert feature_labels == ["冷链多温层拣货", "温层库存看板"]
    mindmap_json = json.dumps(mindmap, ensure_ascii=False)
    assert (
        "hours" not in mindmap_json
        and "验收标准" not in mindmap_json
        and "业务规则" not in mindmap_json
        and "流程" not in mindmap_json
        and "门店按常温" not in mindmap_json
    )

    # 2. List view: dense row with name, truncated brief, endpoint / role, status, hours.
    list_rows = internal_views["list"]
    assert len(list_rows) == 2
    primary_row = next(row for row in list_rows if row["id"] == requirement_id)
    assert (
        primary_row["name"] == "冷链多温层拣货"
        and primary_row["level1"] == "冷链履约"
        and primary_row["level2"] == "温层拣货"
        and primary_row["roles"] == ["门店店员"]
        and primary_row["terminals"] == ["微信小程序"]
        and primary_row["status"] == "included"
        and primary_row["hours"] == 46.0
        and primary_row["brief"].startswith("门店按常温")
        and primary_row["brief"].endswith("…")
        and "验收标准" not in primary_row["brief"]
        and "临期商品不得进入正常拣货波次" not in primary_row["brief"]
    )

    customer_rows = customer_views["list"]
    customer_primary = next(row for row in customer_rows if row["id"] == requirement_id)
    assert "hours" not in customer_primary and "source_label" not in customer_primary

    _check_writing_evidence(captured, internal, customer)

    # 4. Real DOCX unzip: preview projection and both download audiences match.
    _assert_document_downloads(client, project_id, internal, customer)

    # 5. No-facts requirement gets an internal prompt, never invented acceptance.
    _assert_minimal_document(internal_views, internal, minimal_id)

    # 6. Toolbar and document-tab downloads are backed by the same projection.
    _assert_repeat_document(client, project_id)

    # 7. Approved lock snapshot still wins over later project edits.
    _assert_locked_document(client, project_id, requirement_id)
