import json
import zipfile

from app.ingest.parsers import parse_file


def test_xmind_parser_keeps_node_path(tmp_path):
    path = tmp_path / "refund.xmind"
    payload = [
        {
            "title": "Sheet1",
            "rootTopic": {
                "id": "root",
                "title": "退款需求",
                "children": {
                    "attached": [
                        {
                            "id": "n1",
                            "title": "订单退款",
                            "children": {
                                "attached": [
                                    {"id": "n2", "title": "原路退回"},
                                    {"id": "n3", "title": "退到余额"},
                                ]
                            },
                        }
                    ]
                },
            },
        }
    ]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("content.json", json.dumps(payload, ensure_ascii=False))

    result = parse_file(path)
    assert result.status == "parsed"
    assert result.doc_type == "xmind"
    paths = {fragment.node_path for fragment in result.fragments}
    assert "Sheet1 / 退款需求 / 订单退款 / 原路退回" in paths
    assert all(fragment.locator_type == "xmind_node" for fragment in result.fragments)
    assert result.fragments[0].locator["topic_id"] == "root"


def test_docx_parser_keeps_paragraph_locator(tmp_path):
    import docx

    path = tmp_path / "requirement.docx"
    document = docx.Document()
    document.add_paragraph("会员积分需求")
    document.add_paragraph("订单完成后按实付金额发放积分")
    document.save(str(path))

    result = parse_file(path)
    assert result.status == "parsed"
    assert result.doc_type == "docx"
    assert result.fragments[0].locator_type == "docx_paragraph"
    assert result.fragments[0].locator["paragraph"] == 0
    assert "会员积分" in result.fragments[0].text


def test_xlsx_parser_keeps_sheet_and_row(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "functions.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "功能清单"
    sheet.append(["模块", "功能", "工时"])
    sheet.append(["订单", "退款", "8"])
    workbook.save(str(path))

    result = parse_file(path)
    assert result.status == "parsed"
    assert result.doc_type == "xlsx"
    assert len(result.fragments) == 1
    fragment = result.fragments[0]
    assert fragment.locator_type == "xlsx_row"
    assert fragment.locator["sheet"] == "功能清单"
    assert fragment.locator["row"] == 2
    assert "退款" in fragment.text


def test_pdf_parser_keeps_page_and_bbox(tmp_path):
    import pymupdf

    path = tmp_path / "requirement.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "订单退款需求")
    document.save(str(path))
    document.close()

    result = parse_file(path)
    assert result.status == "parsed"
    assert result.doc_type == "pdf"
    assert result.fragments
    fragment = result.fragments[0]
    assert fragment.locator_type in {"pdf_block", "pdf_page"}
    assert fragment.locator["page"] == 1
    if fragment.locator_type == "pdf_block":
        assert len(fragment.locator["bbox"]) == 4
