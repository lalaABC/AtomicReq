from copy import deepcopy

from app.core.db import engine
from app.models import (
    Atom,
    AtomVersion,
    Baseline,
    Project,
    ProjectRequirement,
    ProjectReview,
    Tenant,
)
from sqlmodel import Session, select


def _create_published_atom(
    client,
    *,
    code: str,
    name: str,
    estimate: dict[str, float | int],
    statement: str = "标准功能描述",
    module_id: str | None = None,
) -> dict:
    payload = {
        "code": code,
        "name": name,
        "module_path": "电商/交易",
        "domain": "电商",
        "module_id": module_id,
        "statement": statement,
        "scope": {"terminals": ["小程序", "管理后台"], "roles": ["买家", "运营"]},
        "rules": ["默认业务规则"],
        "exclusions": ["不含定制财务对账"],
        "estimate": estimate,
        "acceptance": [
            {
                "scenario": "主流程通过",
                "given": "前置条件满足",
                "when": "执行业务操作",
                "then": "系统返回预期结果",
                "category": "main",
            },
            {
                "scenario": "异常场景拦截",
                "given": "参数不合法",
                "when": "提交请求",
                "then": "系统拒绝并提示错误",
                "category": "exception",
            },
        ],
    }
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    detail = client.get(f"/api/v1/atoms/{atom['id']}")
    assert detail.status_code == 200, detail.text
    return detail.json()


def test_three_tier_assembly_hours_and_solution_disabled_trimming(client):
    """Contract: L1 solution and L2 module variant aggregate real hours;
    local_estimate_override takes precedence. solution disabled_atom_codes trims optional
    items only.
    """
    mod_res = client.post(
        "/api/v1/modules",
        json={"code": "MOD-TRADE", "name": "商品交易与订单履约", "owner_team": "交易组"},
    )
    assert mod_res.status_code == 200, mod_res.text
    module_id = mod_res.json()["id"]

    # Atom 1: 10h total (required)
    atom_cart = _create_published_atom(
        client,
        code="AT-CART-STD",
        name="标准购物车",
        estimate={"product": 1, "design": 1, "frontend": 3, "backend": 3, "test": 2},
        module_id=module_id,
    )
    # Atom 2: 8h base, will be overridden to 12h in module variant (required)
    atom_checkout = _create_published_atom(
        client,
        code="AT-CHECKOUT",
        name="标准结算下单",
        estimate={"product": 1, "design": 1, "frontend": 2, "backend": 3, "test": 1},
        module_id=module_id,
    )
    # Atom 3: 6h total (optional)
    atom_coupon = _create_published_atom(
        client,
        code="AT-COUPON-OPT",
        name="优惠券核销",
        estimate={"product": 1, "design": 0, "frontend": 2, "backend": 2, "test": 1},
        module_id=module_id,
    )

    mv_res = client.post(
        "/api/v1/module-variants",
        json={
            "module_id": module_id,
            "code": "MV-TRADE-STD",
            "name": "商品交易·标准版",
            "diff_note": "面向常规零售电商的标准交易闭环",
            "tech_stack": ["Vue3", "FastAPI"],
            "status": "active",
        },
    )
    assert mv_res.status_code == 200, mv_res.text
    mv_id = mv_res.json()["id"]

    r1 = client.post(
        f"/api/v1/module-variants/{mv_id}/items",
        json={
            "atom_id": atom_cart["id"],
            "feature_group": "在线下单与购物车",
            "requirement_mode": "required",
            "sort_order": 1,
        },
    )
    assert r1.status_code == 200, r1.text

    r2 = client.post(
        f"/api/v1/module-variants/{mv_id}/items",
        json={
            "atom_id": atom_checkout["id"],
            "feature_group": "在线下单与购物车",
            "requirement_mode": "required",
            "sort_order": 2,
            "local_estimate_override": {
                "product": 2,
                "design": 1,
                "frontend": 3,
                "backend": 4,
                "test": 2,
            },
        },
    )
    assert r2.status_code == 200, r2.text

    r3 = client.post(
        f"/api/v1/module-variants/{mv_id}/items",
        json={
            "atom_id": atom_coupon["id"],
            "feature_group": "营销促销",
            "requirement_mode": "optional",
            "sort_order": 3,
        },
    )
    assert r3.status_code == 200, r3.text

    mv_detail = client.get(f"/api/v1/module-variants/{mv_id}").json()
    # 10 (cart) + 12 (checkout override) + 6 (coupon) = 28h
    assert mv_detail["total_hours"] == 28.0
    assert mv_detail["total_days"] == 3.5
    assert mv_detail["role_hours"] == {
        "product": 4.0,
        "design": 2.0,
        "frontend": 8.0,
        "backend": 9.0,
        "test": 5.0,
    }
    assert len(mv_detail["groups"]) == 2

    # Create L1 IndustrySolution and bind MV-TRADE-STD
    sol_res = client.post(
        "/api/v1/industry-solutions",
        json={
            "industry_name": "生鲜冷链B2B",
            "code": "SOL-FRESH-B2B",
            "name": "生鲜冷链B2B标准方案",
            "description": "面向多温层生鲜批发的标准售前方案",
            "terminals": ["买家小程序", "运营管理后台"],
            "tech_stack": {"frontend": "Vue3", "backend": "FastAPI", "db": "PostgreSQL"},
            "rule_ids": ["RL-FREIGHT-01"],
            "flow_ids": ["FL-REFUND-AUDIT"],
            "status": "active",
        },
    )
    assert sol_res.status_code == 200, sol_res.text
    sol_id = sol_res.json()["id"]

    bound = client.post(
        f"/api/v1/industry-solutions/{sol_id}/modules",
        json={"module_variant_id": mv_id, "sort_order": 1},
    )
    assert bound.status_code == 200, bound.text
    sol_detail = bound.json()
    assert sol_detail["total_hours"] == 28.0
    assert sol_detail["active_item_count"] == 3
    assert sol_detail["disabled_item_count"] == 0

    # Trim optional feature AT-COUPON-OPT at solution level -> deduct 6h => 22h
    trimmed = client.patch(
        f"/api/v1/industry-solutions/{sol_id}/disabled-atoms",
        json={"atom_code": "AT-COUPON-OPT", "disabled": True},
    )
    assert trimmed.status_code == 200, trimmed.text
    trimmed_data = trimmed.json()
    assert trimmed_data["disabled_atom_codes"] == ["AT-COUPON-OPT"]
    assert trimmed_data["total_hours"] == 22.0
    assert trimmed_data["active_item_count"] == 2
    assert trimmed_data["disabled_item_count"] == 1
    assert trimmed_data["modules"][0]["base_total_hours"] == 28.0
    assert trimmed_data["modules"][0]["total_hours"] == 22.0

    # Underlying module variant master is NOT polluted
    mv_after_trim = client.get(f"/api/v1/module-variants/{mv_id}").json()
    assert mv_after_trim["total_hours"] == 28.0

    # Required atom cannot be disabled at solution level
    bad_trim = client.patch(
        f"/api/v1/industry-solutions/{sol_id}/disabled-atoms",
        json={"atom_code": "AT-CART-STD", "disabled": True},
    )
    assert bad_trim.status_code == 400
    assert bad_trim.json()["error"]["code"] == "REQUIRED_ATOM_CANNOT_DISABLE"

    # Re-enable optional atom -> back to 28h
    restored = client.patch(
        f"/api/v1/industry-solutions/{sol_id}/disabled-atoms",
        json={"atom_code": "AT-COUPON-OPT", "disabled": False},
    )
    assert restored.status_code == 200
    assert restored.json()["total_hours"] == 28.0
    assert restored.json()["disabled_atom_codes"] == []


def test_cow_strategy_a_fork_variant_does_not_pollute_other_modules(client):
    """Contract: Strategy A (fork_variant) derives a new Atom + published AtomVersion
    and replaces ONLY the edited item row; other modules sharing the original atom stay untouched.
    """
    atom_cart = _create_published_atom(
        client,
        code="AT-CART-STD",
        name="标准购物车",
        estimate={"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},  # 7h
    )

    mv1 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-RETAIL", "name": "零售标准交易模块", "status": "active"},
    ).json()
    mv2 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-COLDCHAIN", "name": "生鲜冷链交易模块", "status": "active"},
    ).json()

    item1 = client.post(
        f"/api/v1/module-variants/{mv1['id']}/items",
        json={"atom_id": atom_cart["id"], "feature_group": "购物车"},
    ).json()["item_id"]
    item2 = client.post(
        f"/api/v1/module-variants/{mv2['id']}/items",
        json={"atom_id": atom_cart["id"], "feature_group": "购物车"},
    ).json()["item_id"]
    assert item1 != item2

    # Edit inside MV-COLDCHAIN using default strategy (fork_variant)
    fork_res = client.post(
        f"/api/v1/module-variants/{mv2['id']}/items/{item2}/edit-feature",
        json={
            "name": "冷链多温层按箱报货车",
            "statement": "支持常温/冷藏/冷冻三温层分仓校验与按箱起订。",
            "estimate": {"product": 2, "design": 1, "frontend": 4, "backend": 5, "test": 2},  # 14h
        },
    )
    assert fork_res.status_code == 200, fork_res.text
    fork_data = fork_res.json()
    assert fork_data["strategy"] == "fork_variant"
    assert fork_data["atom_code"] == "AT-CART-STD-V2"
    assert fork_data["semver"] == "1.0.0"
    assert fork_data["affected_module_variant_ids"] == [mv2["id"]]
    assert fork_data["variant"]["total_hours"] == 14.0

    # MV-RETAIL is completely untouched: still references AT-CART-STD with 7h
    mv1_after = client.get(f"/api/v1/module-variants/{mv1['id']}").json()
    assert mv1_after["total_hours"] == 7.0
    assert mv1_after["items"][0]["atom_id"] == atom_cart["id"]
    assert mv1_after["items"][0]["atom_code"] == "AT-CART-STD"

    # New atom exists in standard feature library as published
    new_atom_detail = client.get(f"/api/v1/atoms/{fork_data['atom_id']}").json()
    assert new_atom_detail["code"] == "AT-CART-STD-V2"
    assert new_atom_detail["status"] == "published"
    assert new_atom_detail["current_version"]["status"] == "published"


def test_cow_strategy_b_update_master_syncs_modules_but_never_mutates_locked_snapshots(client):
    """Contract: Strategy B (update_master) creates a new minor published AtomVersion,
    syncs all referencing ModuleVariantItems and NEVER mutates any Baseline or ProjectReview
    snapshot.
    """
    atom_pay = _create_published_atom(
        client,
        code="AT-ORDER-PAY",
        name="订单在线支付",
        estimate={"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 1},  # 10h
    )
    orig_version_id = atom_pay["current_version"]["id"]

    mv1 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-PAY-A", "name": "支付模块A", "status": "active"},
    ).json()
    mv2 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-PAY-B", "name": "支付模块B", "status": "active"},
    ).json()

    item1 = client.post(
        f"/api/v1/module-variants/{mv1['id']}/items",
        json={"atom_id": atom_pay["id"], "feature_group": "支付收银"},
    ).json()["item_id"]
    client.post(
        f"/api/v1/module-variants/{mv2['id']}/items",
        json={"atom_id": atom_pay["id"], "feature_group": "支付收银"},
    )

    # Create a locked Baseline & approved ProjectReview snapshot referencing AT-ORDER-PAY v1.0.0
    snapshot_payload = {
        "total_hours": 10.0,
        "requirements": [
            {
                "atom_id": atom_pay["id"],
                "atom_version_id": orig_version_id,
                "code": "AT-ORDER-PAY",
                "semver": "1.0.0",
                "estimate": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 1},
            }
        ],
    }
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        project = Project(tenant_id=tenant.id, code="PRJ-SNAP-1", name="锁版验证项目")
        session.add(project)
        session.flush()
        session.add(
            ProjectRequirement(
                tenant_id=tenant.id,
                project_id=project.id,
                code="AT-ORDER-PAY",
                name="订单在线支付",
                atom_version_id=orig_version_id,
                estimate={"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 1},
            )
        )
        baseline = Baseline(
            tenant_id=tenant.id,
            project_id=project.id,
            kind="D",
            version="D1",
            snapshot=deepcopy(snapshot_payload),
            content_hash="sha256-locked-baseline-hash",
        )
        session.add(baseline)
        session.flush()
        review = ProjectReview(
            tenant_id=tenant.id,
            project_id=project.id,
            baseline_id=baseline.id,
            version=1,
            status="approved",
            baseline_hash="sha256-locked-baseline-hash",
            approved_snapshot=deepcopy(snapshot_payload),
            approved_hash="sha256-locked-approved-hash",
            total_hours_before=10.0,
            total_hours_after=10.0,
        )
        session.add(review)
        session.commit()
        baseline_id = baseline.id
        review_id = review.id

    # Execute Strategy B: update_master
    master_res = client.post(
        f"/api/v1/module-variants/{mv1['id']}/items/{item1}/edit-feature",
        json={
            "strategy": "update_master",
            "statement": "支持微信、支付宝及对公转账凭证上传（工时校准）。",
            "estimate": {"product": 2, "design": 1, "frontend": 4, "backend": 6, "test": 2},  # 15h
        },
    )
    assert master_res.status_code == 200, master_res.text
    master_data = master_res.json()
    assert master_data["strategy"] == "update_master"
    assert master_data["atom_id"] == atom_pay["id"]
    assert master_data["semver"] == "0.2.0"
    assert set(master_data["affected_module_variant_ids"]) == {mv1["id"], mv2["id"]}

    # Both MV-PAY-A and MV-PAY-B synced to v0.2.0 with 15h
    mv1_after = client.get(f"/api/v1/module-variants/{mv1['id']}").json()
    mv2_after = client.get(f"/api/v1/module-variants/{mv2['id']}").json()
    assert mv1_after["total_hours"] == 15.0
    assert mv1_after["items"][0]["atom_semver"] == "0.2.0"
    assert mv2_after["total_hours"] == 15.0
    assert mv2_after["items"][0]["atom_semver"] == "0.2.0"
    assert mv2_after["items"][0]["atom_version_id"] == master_data["atom_version_id"]

    # Locked Baseline & ProjectReview snapshots are 100% immutable
    with Session(engine) as session:
        b_after = session.get(Baseline, baseline_id)
        r_after = session.get(ProjectReview, review_id)
        assert b_after is not None and r_after is not None
        assert b_after.snapshot == snapshot_payload
        assert b_after.content_hash == "sha256-locked-baseline-hash"
        assert r_after.approved_snapshot == snapshot_payload
        assert r_after.baseline_hash == "sha256-locked-baseline-hash"
        assert r_after.approved_hash == "sha256-locked-approved-hash"
        assert r_after.total_hours_before == 10.0
        assert r_after.total_hours_after == 10.0


def test_cow_strategy_c_local_override_does_not_write_atom_library(client):
    """Contract: Strategy C (local_override) updates only ModuleVariantItem metadata/override
    and does not create any Atom or AtomVersion rows.
    """
    atom_ship = _create_published_atom(
        client,
        code="AT-LOGISTICS",
        name="物流轨迹查询",
        estimate={"product": 1, "design": 0, "frontend": 2, "backend": 2, "test": 1},  # 6h
    )
    mv1 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-LOG-1", "name": "履约模块1", "status": "active"},
    ).json()
    mv2 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-LOG-2", "name": "履约模块2", "status": "active"},
    ).json()
    item1 = client.post(
        f"/api/v1/module-variants/{mv1['id']}/items",
        json={
            "atom_id": atom_ship["id"],
            "feature_group": "订单履约",
            "requirement_mode": "required",
        },
    ).json()["item_id"]
    client.post(
        f"/api/v1/module-variants/{mv2['id']}/items",
        json={
            "atom_id": atom_ship["id"],
            "feature_group": "订单履约",
            "requirement_mode": "required",
        },
    )

    with Session(engine) as session:
        atoms_before = len(session.exec(select(Atom)).all())
        versions_before = len(session.exec(select(AtomVersion)).all())

    res = client.post(
        f"/api/v1/module-variants/{mv1['id']}/items/{item1}/edit-feature",
        json={
            "strategy": "local_override",
            "feature_group": "冷链温控追踪",
            "requirement_mode": "optional",
            "local_estimate_override": {
                "product": 1,
                "design": 1,
                "frontend": 3,
                "backend": 4,
                "test": 1,
            },  # 10h
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["strategy"] == "local_override"
    assert data["variant"]["total_hours"] == 10.0
    assert data["variant"]["items"][0]["feature_group"] == "冷链温控追踪"
    assert data["variant"]["items"][0]["requirement_mode"] == "optional"

    with Session(engine) as session:
        assert len(session.exec(select(Atom)).all()) == atoms_before
        assert len(session.exec(select(AtomVersion)).all()) == versions_before

    # MV-LOG-2 untouched
    mv2_after = client.get(f"/api/v1/module-variants/{mv2['id']}").json()
    assert mv2_after["total_hours"] == 6.0
    assert mv2_after["items"][0]["feature_group"] == "订单履约"
    assert mv2_after["items"][0]["requirement_mode"] == "required"


def test_bidirectional_lineage_and_delete_protection(client):
    """Contract: Lineage endpoints trace Atom -> ModuleVariants and ModuleVariant ->
    IndustrySolutions.
    deleting a referenced ModuleVariant is rejected with 409 and full reference list
    (0 orphans).
    """
    atom = _create_published_atom(
        client,
        code="AT-MEMBER-LOGIN",
        name="会员手机号登录",
        estimate={"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
    )
    mv1 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-AUTH-STD", "name": "用户认证·标准版", "status": "active"},
    ).json()
    mv2 = client.post(
        "/api/v1/module-variants",
        json={"code": "MV-AUTH-B2B", "name": "用户认证·B2B资质版", "status": "active"},
    ).json()
    client.post(
        f"/api/v1/module-variants/{mv1['id']}/items",
        json={"atom_id": atom["id"], "feature_group": "登录认证"},
    )
    client.post(
        f"/api/v1/module-variants/{mv2['id']}/items",
        json={"atom_id": atom["id"], "feature_group": "企业账号登录"},
    )

    sol = client.post(
        "/api/v1/industry-solutions",
        json={
            "industry_name": "连锁零售",
            "code": "SOL-RETAIL-01",
            "name": "连锁零售标准方案",
            "status": "active",
        },
    ).json()
    client.post(
        f"/api/v1/industry-solutions/{sol['id']}/modules",
        json={"module_variant_id": mv1["id"], "sort_order": 1},
    )

    # Atom -> ModuleVariant lineage
    atom_lineage = client.get(f"/api/v1/asset-hierarchy/atoms/{atom['id']}/lineage")
    assert atom_lineage.status_code == 200, atom_lineage.text
    al_data = atom_lineage.json()
    assert al_data["reference_count"] == 2
    assert {row["code"] for row in al_data["module_variants"]} == {"MV-AUTH-STD", "MV-AUTH-B2B"}

    # ModuleVariant -> IndustrySolution lineage
    mv_lineage = client.get(f"/api/v1/asset-hierarchy/module-variants/{mv1['id']}/lineage")
    assert mv_lineage.status_code == 200, mv_lineage.text
    ml_data = mv_lineage.json()
    assert ml_data["reference_count"] == 1
    assert ml_data["industry_solutions"][0]["solution_id"] == sol["id"]
    assert ml_data["industry_solutions"][0]["code"] == "SOL-RETAIL-01"

    # Delete protection: referenced module variant cannot be deleted (409 + references list)
    blocked = client.delete(f"/api/v1/module-variants/{mv1['id']}")
    assert blocked.status_code == 409, blocked.text
    err = blocked.json()["error"]
    assert err["code"] == "MODULE_VARIANT_IN_USE"
    assert len(err["references"]) == 1
    assert err["references"][0]["solution_id"] == sol["id"]
    assert err["references"][0]["code"] == "SOL-RETAIL-01"

    # Unbind from solution -> lineage drops to 0 -> deletion succeeds
    unbound = client.delete(f"/api/v1/industry-solutions/{sol['id']}/modules/{mv1['id']}")
    assert unbound.status_code == 200, unbound.text
    mv_lineage_after = client.get(
        f"/api/v1/asset-hierarchy/module-variants/{mv1['id']}/lineage"
    ).json()
    assert mv_lineage_after["reference_count"] == 0

    deleted = client.delete(f"/api/v1/module-variants/{mv1['id']}")
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["status"] == "deleted"

    # Atom lineage now shows only MV-AUTH-B2B (0 orphan items)
    atom_lineage_after = client.get(f"/api/v1/asset-hierarchy/atoms/{atom['id']}/lineage").json()
    assert atom_lineage_after["reference_count"] == 1
    assert atom_lineage_after["module_variants"][0]["code"] == "MV-AUTH-B2B"
