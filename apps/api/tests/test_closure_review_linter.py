"""闭环审核确定性预检、问题合并与终判的单元测试（不调用模型）。"""

from __future__ import annotations

from app.services import closure_review_linter, closure_review_model


def _requirement(requirement_id: str = "req-1", **extra) -> dict:
    row = {
        "id": requirement_id,
        "code": "R-001",
        "name": "订单退款",
        "description": "客服提交退款，财务复核后原路退回。",
        "role": "客服",
        "terminal": "admin",
        "layer": "backend",
        "page_name": None,
        "backend_dependencies": [],
        "acceptance": [{"scenario": "未发货全额退款", "then": "原路退回"}],
    }
    row.update(extra)
    return row


def _scope(*rows: dict, questions: list[dict] | None = None) -> dict:
    return {"requirements": list(rows), "confirmation_questions": questions or []}


def _titles(issues: list[dict]) -> list[str]:
    return [issue["title"] for issue in issues]


def test_lint_open_required_question_is_clarify():
    issues = closure_review_linter.lint_scope(
        _scope(
            _requirement(),
            questions=[
                {"question": "退款是否需要财务复核？", "required": True, "status": "open"},
                {"question": "已答复的问题", "required": True, "status": "confirmed"},
                {"question": "非必答问题", "required": False, "status": "open"},
            ],
        )
    )
    assert _titles(issues) == ["必答问题尚未确认"]
    assert issues[0]["severity"] == "clarify"
    assert issues[0]["requirement_ids"] == []
    assert "财务复核" in issues[0]["evidence"]


def test_lint_missing_terminal_and_role():
    issues = closure_review_linter.lint_scope(
        _scope(
            _requirement(terminal=None, terminals=[], role=None, roles=[]),
        )
    )
    by_title = {issue["title"]: issue for issue in issues}
    assert "未说明适用于哪些业务端" in by_title
    assert "未说明主要业务角色" in by_title
    for issue in by_title.values():
        assert issue["severity"] == "clarify"
        assert issue["requirement_ids"] == ["req-1"]
    # standard scope 的有效角色/业务端同样算数。
    inherited = closure_review_linter.lint_scope(
        _scope(_requirement(role=None, terminal=None, roles=["买家"], terminals=["mobile"]))
    )
    assert inherited == []


def test_lint_frontend_layer_requires_page_name():
    missing = closure_review_linter.lint_scope(_scope(_requirement(layer="frontend")))
    assert _titles(missing) == ["未说明所属页面"]
    both = closure_review_linter.lint_scope(_scope(_requirement(layer="both", page_name="")))
    assert _titles(both) == ["未说明所属页面"]
    named = closure_review_linter.lint_scope(
        _scope(_requirement(layer="frontend", page_name="退款详情页"))
    )
    assert named == []


def test_lint_dangling_backend_dependency():
    dangling = closure_review_linter.lint_scope(
        _scope(_requirement(backend_dependencies=["库存扣减", "退款审批"]))
    )
    assert _titles(dangling) == ["依赖的功能不在当前方案中"]
    assert dangling[0]["requirement_ids"] == ["req-1"]
    assert "库存扣减" in dangling[0]["evidence"]

    matched = closure_review_linter.lint_scope(
        _scope(
            _requirement(code="R-REFUND", name="退款审批", backend_dependencies=["退款审批"]),
        )
    )
    assert "依赖的功能不在当前方案中" not in _titles(matched)

    # 子串/超串不算存在：方案只有“订单”时，依赖“订单退款”必须报。
    container_missing = closure_review_linter.lint_scope(
        _scope(_requirement(name="订单", backend_dependencies=["订单退款"]))
    )
    assert _titles(container_missing) == ["依赖的功能不在当前方案中"]
    # 反向也一样：方案只有“订单退款”时，依赖“订单”必须报。
    contained_missing = closure_review_linter.lint_scope(
        _scope(_requirement(name="订单退款", backend_dependencies=["订单"]))
    )
    assert _titles(contained_missing) == ["依赖的功能不在当前方案中"]
    # 只差空白与大小写时仍算同一功能。
    whitespace_match = closure_review_linter.lint_scope(
        _scope(_requirement(name="Refund Approval", backend_dependencies=[" refund  approval "]))
    )
    assert "依赖的功能不在当前方案中" not in _titles(whitespace_match)


def test_lint_acceptance_skips_readonly_and_config_but_flags_changes():
    readonly = closure_review_linter.lint_scope(
        _scope(
            _requirement(
                name="订单查询",
                description="客服按订单号查询订单明细并查看物流状态。",
                acceptance=[],
            )
        )
    )
    assert "缺少可验收的完成标准" not in _titles(readonly)

    config = closure_review_linter.lint_scope(
        _scope(
            _requirement(
                name="字典配置",
                description="维护退款原因字典配置项。",
                acceptance=[],
            )
        )
    )
    assert "缺少可验收的完成标准" not in _titles(config)

    change = closure_review_linter.lint_scope(
        _scope(
            _requirement(
                name="退款提交",
                description="客服提交退款申请，财务复核。",
                acceptance=[],
            )
        )
    )
    assert _titles(change) == ["缺少可验收的完成标准"]
    assert change[0]["requirement_ids"] == ["req-1"]
    assert change[0]["severity"] == "clarify"

    # 变更类关键词优先于配置类：名字里带配置/参数但含写操作，仍要求验收。
    change_cases = [
        ("退款配置审批", "维护退款配置并提交审批。"),
        ("门店参数导入", "导入门店参数。"),
    ]
    for name, description in change_cases:
        flagged = closure_review_linter.lint_scope(
            _scope(_requirement(name=name, description=description, acceptance=[]))
        )
        assert _titles(flagged) == ["缺少可验收的完成标准"], name

    # 纯配置仍然豁免。
    pure_config = closure_review_linter.lint_scope(
        _scope(_requirement(name="字典配置", description="维护字典配置项。", acceptance=[]))
    )
    assert "缺少可验收的完成标准" not in _titles(pure_config)


def test_lint_empty_acceptance_entries_are_not_acceptance():
    for empty in ([{}], [""], ["   "], [None], [{"scenario": ""}], [{1: ""}]):
        flagged = closure_review_linter.lint_scope(
            _scope(_requirement(name="退款提交", description="客服提交退款。", acceptance=empty))
        )
        assert _titles(flagged) == ["缺少可验收的完成标准"], empty

    filled = closure_review_linter.lint_scope(
        _scope(
            _requirement(
                name="退款提交",
                description="客服提交退款。",
                acceptance=[{"scenario": "未发货全额退款", "then": "原路退回"}],
            )
        )
    )
    assert filled == []


def test_lint_clean_scope_has_no_issues():
    assert closure_review_linter.lint_scope(_scope(_requirement())) == []


def _issue(title: str, dimension: str = "异常与退回", ids: list[str] | None = None) -> dict:
    return {
        "title": title,
        "dimension": dimension,
        "severity": "clarify",
        "requirement_ids": ids if ids is not None else ["req-1"],
        "evidence": "证据",
        "suggestion": "建议",
        "suggested_answers": ["超时未审自动提醒负责人", "超时未审自动退回发起人"],
    }


def _model_result(verdict: str, issues: list[dict]) -> dict:
    return {
        "ok": True,
        "model": "mock/closure",
        "data": {"verdict": verdict, "summary": "审核总结", "issues": issues},
    }


def test_merge_issues_dedupes_by_ids_dimension_and_title():
    deterministic = [_issue("缺少验收标准", ids=["req-1", "req-2"])]
    model_issues = [
        _issue("缺少验收标准", ids=["req-2", "req-1"]),
        _issue("跨需求交接断点", dimension="正常处理与交接"),
    ]
    merged = closure_review_model.merge_issues(deterministic, model_issues)
    assert _titles(merged) == ["缺少验收标准", "跨需求交接断点"]
    assert merged[0]["requirement_ids"] == ["req-1", "req-2"]
    assert len(merged) <= closure_review_model.MAX_ISSUES


def test_merge_issues_stays_within_max_issues():
    deterministic = [_issue(f"硬伤 {index}") for index in range(30)]
    model_issues = [_issue(f"模型问题 {index}") for index in range(30)]
    merged = closure_review_model.merge_issues(deterministic, model_issues)
    assert len(merged) == closure_review_model.MAX_ISSUES
    assert merged[0]["title"] == "硬伤 0"


def test_deterministic_clarify_forces_gaps_even_if_model_says_closed():
    scope = _scope(_requirement())
    deterministic = [_issue("未说明适用于哪些业务端", dimension="发起与角色")]
    result = closure_review_model.validate_result(_model_result("closed", []), scope, deterministic)
    assert result["verdict"] == "gaps"
    assert _titles(result["issues"]) == ["未说明适用于哪些业务端"]


def _model_result_with_summary(verdict: str, summary: str, issues: list[dict]) -> dict:
    return {
        "ok": True,
        "model": "mock/closure",
        "data": {"verdict": verdict, "summary": summary, "issues": issues},
    }


def test_corrected_verdict_replaces_closed_summary():
    result = closure_review_model.validate_result(
        _model_result_with_summary("closed", "当前方案已形成完整的业务闭环。", []),
        _scope(_requirement()),
        [_issue("未说明所属页面", dimension="正常处理与交接")],
    )
    assert result["verdict"] == "gaps"
    assert "已形成完整" not in result["summary"]
    assert "系统预检" in result["summary"] and "有缺口" in result["summary"]


def test_uncorrected_verdict_keeps_model_summary():
    kept = closure_review_model.validate_result(
        _model_result_with_summary("gaps", "方案仍有未闭环的业务缺口。", [_issue("缺审批")]),
        _scope(_requirement()),
        [],
    )
    assert kept["verdict"] == "gaps"
    assert kept["summary"] == "方案仍有未闭环的业务缺口。"


def test_model_closed_without_deterministic_issues_stays_closed():
    result = closure_review_model.validate_result(
        _model_result("closed", []), _scope(_requirement()), []
    )
    assert result["verdict"] == "closed"
    assert result["issues"] == []


def test_model_gaps_can_be_supported_by_deterministic_issues_alone():
    result = closure_review_model.validate_result(
        _model_result("gaps", []),
        _scope(_requirement()),
        [_issue("缺少所属页面", dimension="正常处理与交接")],
    )
    assert result["verdict"] == "gaps"
    assert _titles(result["issues"]) == ["缺少所属页面"]


def _open_question_scope() -> dict:
    return _scope(
        _requirement(),
        questions=[
            {"question": "退款是否需要财务复核？", "required": True, "status": "open"},
        ],
    )


def test_open_question_closed_is_corrected_to_gaps_with_deterministic_issue():
    deterministic = [_issue("必答问题尚未确认", dimension="前置数据与规则", ids=[])]
    result = closure_review_model.validate_result(
        _model_result("closed", []), _open_question_scope(), deterministic
    )
    assert result["verdict"] == "gaps"
    assert _titles(result["issues"]) == ["必答问题尚未确认"]


def test_open_question_closed_corrected_to_gaps_without_deterministic_issue():
    """2.0 起模型谎报 closed 不再 502：存在未答必答题时终判被校正为 gaps。"""
    result = closure_review_model.validate_result(
        _model_result("closed", []), _open_question_scope(), []
    )
    assert result["verdict"] == "gaps"
