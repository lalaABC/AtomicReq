from app.extract.canonical_atom import Atom
from app.extract.canonical_behavior import behavior_of
from app.extract.canonical_infer import _infer_module, _infer_terminal_and_role
from app.extract.canonical_lexicon import clean_text
from app.extract.canonical_report import _is_ready
from app.extract.canonical_similarity import merge_groups
from app.extract.canonical_split import Clause, split_clauses


def _atom(
    statement: str,
    *,
    action: str = "查看",
    role: str = "用户",
    terminal: str = "小程序",
    domain: str = "trade",
    quality: float = 0.85,
    name: str | None = None,
) -> Atom:
    return Atom(
        statement=statement,
        name=name or statement,
        module="订单 / 订单列表",
        domain=domain,
        role=role,
        terminal=terminal,
        action=action,
        requirement_type="functional",
        subtype="",
        form="query",
        conditions=[],
        rules=["前置条件满足后执行"],
        exclusions=[],
        acceptance=[],
        estimate={"product": 1, "design": 1, "frontend": 1, "backend": 1, "test": 1},
        quality=quality,
        reasons=[],
        variants=[],
        terminal_inferred=False,
        role_inferred=False,
        module_from_context=True,
        source="test",
        canonical_key="test",
    )


def test_clean_text_removes_numbering_and_spacing() -> None:
    assert clean_text(" 1. 用户 查看 订单 ") == "用户查看订单"
    assert clean_text("（2）提交申请") == "提交申请"


def test_split_verb_enumeration_shares_object() -> None:
    clauses = split_clauses("新增、修改、删除服务人员信息")
    assert [clause.text for clause in clauses] == [
        "新增服务人员信息",
        "修改服务人员信息",
        "删除服务人员信息",
    ]


def test_split_shared_object_conjunction() -> None:
    clauses = split_clauses("查看和导出未回访的订单列表")
    assert [clause.text for clause in clauses] == [
        "查看未回访的订单列表",
        "导出未回访的订单列表",
    ]


def test_combine_noun_and_action() -> None:
    clauses = split_clauses("树形部门结构,支持编辑")
    assert [clause.text for clause in clauses] == ["编辑树形部门结构"]


def test_behavior_expands_ui_nouns() -> None:
    assert behavior_of(Clause("入库记录"))[0] == "查看入库记录"
    assert behavior_of(Clause("商品详情页"))[0] == "访问商品详情页"
    assert behavior_of(Clause("链动代理佣金预估展示"))[0] == "展示链动代理佣金预估"


def test_behavior_uses_colon_value_list() -> None:
    clauses = split_clauses("服务标识:自营发货、7天退换、运费说明")
    assert len(clauses) == 1
    assert clauses[0].variants == ["自营发货", "7天退换", "运费说明"]
    assert behavior_of(clauses[0])[0] == "展示服务标识"


def test_module_drops_project_root_and_keeps_section() -> None:
    module, from_context = _infer_module(
        ["分销小程序", "登录/注册页", "微信一键授权登录"],
        "分销小程序---20.pdf",
        "微信一键授权登录",
        "account",
    )
    assert module == "登录/注册页"
    assert from_context is True


def test_terminal_and_role_prefer_document_path() -> None:
    row = {"来源文件": "员工手机端APP方案.pdf", "终端": "APP", "角色": ""}
    terminal, role, terminal_inferred, _ = _infer_terminal_and_role(
        row,
        ["客户端（PC网站）", "物流查询", "快递单号查询"],
        "输入完整快递单号进行精确查询",
        "物流查询 / 快递单号查询",
    )
    assert terminal == "PC网站"
    assert terminal_inferred is True
    assert role == "用户"


def test_ready_requires_specific_terminal_and_domain() -> None:
    assert _is_ready(_atom("用户可在小程序查看订单")) is True
    assert _is_ready(_atom("用户可在通用查看订单", terminal="通用")) is False
    assert _is_ready(_atom("用户可在小程序查看订单", domain="other")) is False
    assert (
        _is_ready(
            _atom(
                "用户可在小程序查看列表记录",
                name="查看列表记录",
            )
        )
        is False
    )


def test_merge_groups_merges_same_action_and_keeps_different_action() -> None:
    left = _atom("用户可在小程序查看订单列表")
    right = _atom("用户可在小程序查看订单列表信息")
    different = _atom("用户可在小程序删除订单列表", action="删除")
    left.evidence_count = 2
    right.evidence_count = 4
    merged = merge_groups([left, right, different])
    assert len(merged) == 2
    assert max(atom.evidence_count for atom in merged) == 6
