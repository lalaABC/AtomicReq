import csv

from app.extract.classify import classify_text
from app.extract.cli import extract
from openpyxl import Workbook


def _kind(text: str, context: str = "", source_title: str = "") -> dict:
    return classify_text(text, context=context, source_title=source_title)


def test_atom_process_rule_and_taxonomy_are_distinguished():
    atom = _kind("已支付订单在未发货前，买家可发起全额退款。", "电商/订单/售后")
    assert atom["content_kind"] == "atom"
    assert atom["suggested_action"] == "create_atom"
    assert atom["requirement_subtype"] == "transaction"
    assert atom["business_domain"] in {"trade", "payment", "settlement"}
    assert atom["atomicity"] == "atomic"

    process = _kind("用户提交退款申请 → 商家审核 → 平台介入 → 原路退款", "售后流程")
    assert process["content_kind"] == "business_process"
    assert process["suggested_action"] == "create_process"
    assert process["requirement_subtype"] in {"order_flow", "state_machine"}

    rule = _kind("报销金额超过 5000 元需总监审批。", "OA/报销")
    assert rule["content_kind"] == "business_rule"
    assert rule["rule_type"] == "approval"
    assert rule["requirement_subtype"] == "approval"
    assert rule["requirement_form"] == "validation"
    assert any(item.get("value") == 5000 for item in rule["parameter_clues"])

    taxonomy = _kind("订单管理", "功能清单/模块")
    assert taxonomy["content_kind"] == "taxonomy"
    assert taxonomy["suggested_action"] == "create_taxonomy"


def test_project_specific_rule_is_project_config():
    result = _kind("本项目退款时限按客户要求设置为 24 小时。", "售后")
    assert result["content_kind"] == "business_rule"
    assert result["scope"] == "project"
    assert result["suggested_action"] == "project_config"


def test_non_requirement_and_exclusion_are_distinguished():
    service = _kind("UI界面设计", "项目报价")
    assert service["content_kind"] == "non_requirement"
    assert service["requirement_subtype"] == "service_item"
    quote = _kind("程序工时45+摄像头对接5，合计50", "报价")
    assert quote["content_kind"] == "non_requirement"
    assert quote["requirement_subtype"] == "quote"
    company = _kind("公司地址：郑州市管城区绿都广场B座1209-1214室")
    assert company["content_kind"] == "non_requirement"
    assert _kind("数据库、云函数、文件存储、静态托管")["content_kind"] == "non_requirement"
    questionnaire = _kind("上课听讲时，我感到很吃力", source_title="心理健康调查问卷")
    assert questionnaire["content_kind"] == "non_requirement"

    exclusion = _kind("不支持货到付款。", "支付方式")
    assert exclusion["content_kind"] == "atom"
    assert exclusion["req_type"] == "exclusion"


def test_calculation_rule_keeps_parameter_clue():
    result = _kind("会员积分按实付金额 1:1 发放，退款时扣回。", "会员/积分")
    assert result["content_kind"] == "business_rule"
    assert result["rule_type"] == "calculation"
    assert result["parameterized"] is True


def test_table_title_row_does_not_become_description_column(tmp_path):
    path = tmp_path / "功能清单.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Sheet1"
    sheet.append(["某项目功能清单", "", "", ""])
    sheet.append(["子模块", "功能点", "功能描述", "备注"])
    sheet.append(["登录认证", "账号密码登录", "员工使用后台分发的账号和密码登录", ""])
    workbook.save(path)

    out_dir = tmp_path / "out"
    manifest = extract(tmp_path, out_dir, limit_files=5, types={"xlsx"})
    assert manifest["summary"]["candidates"] == 2
    with (out_dir / "candidates.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    atom_row = next(row for row in rows if "员工使用后台分发的账号和密码登录" in row["原文"])
    assert atom_row["规范化文本"] == "员工使用后台分发的账号和密码登录"
    assert atom_row["内容大类"] == "原子需求"
