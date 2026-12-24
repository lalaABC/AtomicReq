"""结构化澄清问题答案的解析纯函数测试。"""

from app.services.question_writeback import (
    parse_endpoints_answer,
    parse_fields_answer,
    parse_tech_stack_answer,
    structured_project_update,
)


def test_parse_endpoints_answer_dedupes_and_splits():
    assert parse_endpoints_answer("PC Web 管理后台、微信小程序") == [
        "PC Web 管理后台",
        "微信小程序",
    ]
    assert parse_endpoints_answer("PC Web 管理后台，微信小程序；PC Web 管理后台") == [
        "PC Web 管理后台",
        "微信小程序",
    ]
    assert parse_endpoints_answer("  ") == []


def test_parse_tech_stack_answer_reads_grouped_text():
    assert parse_tech_stack_answer("后端：PHP；客户端：Uni-app；管理端：Vue 3") == [
        "PHP",
        "Uni-app",
        "Vue 3",
    ]
    assert parse_tech_stack_answer("后端：Go；未知：X") == ["Go", "未知：X"]
    assert parse_tech_stack_answer("") == []


def test_structured_project_update_only_builds_for_structured_kinds():
    endpoints_update = structured_project_update("endpoints", "PC Web 管理后台、微信小程序")
    assert endpoints_update is not None
    assert endpoints_update.endpoints == ["PC Web 管理后台", "微信小程序"]
    tech_update = structured_project_update("tech_stack", "后端：PHP；管理端：Vue 3")
    assert tech_update is not None
    assert tech_update.tech_stack == ["PHP", "Vue 3"]
    assert structured_project_update("single", "客户确认需要") is None
    assert structured_project_update("endpoints", "") is None


def test_parse_fields_answer_maps_name_and_industry():
    update = parse_fields_answer(
        "项目名称：冷链 B2B 平台；客户名称：万鲜供应链；所属行业：生鲜冷链与供应链"
    )
    assert update is not None
    assert update.name == "冷链 B2B 平台"
    assert update.industry == "生鲜冷链与供应链"


def test_parse_fields_answer_skips_unknown_labels():
    assert parse_fields_answer("客户名称：万鲜供应链") is None
    partial = parse_fields_answer("项目名称：仅改名")
    assert partial is not None
    assert partial.name == "仅改名"
    assert partial.industry is None
