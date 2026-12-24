"""在集成测试中同步执行两版归档，只替换智能体写作，沿用真实来源、编号和工时。"""

from collections import defaultdict
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

from app.services import ai_document_archive, ai_document_jobs, ai_document_writer
from app.services.ai_requirement_document_source import SCOPE_HEADERS, SECTION_OUTLINE
from app.services.project_document.markdown import render_markdown


def _write_document(payload, phase):
    """文案直接取输入事实。实际模型输出校验由 test_ai_document_writer.py 单独覆盖。"""
    ai_document_writer._validate_sources(payload)
    groups = defaultdict(list)
    for feature in payload["requirements"]:
        groups[feature["group"]].append(feature)
    blocks: dict[str, list[dict[str, Any]]] = {
        key: [{"type": "paragraph", "text": title}] for key, title in SECTION_OUTLINE
    }
    blocks["scope"] = []
    for features in groups.values():
        rows, details = [], []
        for feature in features:
            # 排除项是交付边界的一部分，和规则写进同一格。
            rules = "。".join(feature["rules"] + feature["confirmed_constraints"]) or "规则待确认"
            if feature["exclusions"]:
                rules += "。本项不含：" + "、".join(feature["exclusions"])
            rows.append(
                [
                    feature["code"],
                    feature["name"],
                    feature["scope"] or "功能范围待明确",
                    rules,
                    "、".join(feature["acceptance_ids"]),
                ]
            )
            details.extend(feature["roles"] + feature["terminals"] + feature["fields"])
            for process in feature["processes"]:
                details.append(process["name"])
                for step in process["steps"]:
                    details.append(
                        "、".join(
                            str(step[k])
                            for k in ("seq", "type", "role", "terminal", "next", "reject")
                            if step.get(k)
                        )
                    )
        blocks["scope"].append({"type": "table", "headers": SCOPE_HEADERS, "rows": rows})
        if details:
            blocks["scope"].append({"type": "bullets", "items": details})
    document = {
        "title": "归档的需求规格说明书",
        "subtitle": " · ".join(
            [
                "客户交付版" if payload["audience"] == "customer" else "内部评审版",
                payload["project"]["version"],
                phase,
            ]
        ),
        "sections": [
            {"id": key, "title": title, "blocks": blocks[key]} for key, title in SECTION_OUTLINE
        ],
        "conflicts": [],
    }
    ai_document_writer.add_references(document, payload, phase)
    return {**document, "copy_text": render_markdown(document), "model": "测试替身"}


@contextmanager
def archive_writer():
    with patch.object(ai_document_archive, "write_document", side_effect=_write_document) as writer:
        yield writer


def generate_pair(client, project_id, *, expected="empty"):
    """明确生成前不允许下载，模拟同步完成后只读归档。"""
    url = f"/api/v1/projects/{project_id}"
    for audience in ("customer", "internal"):
        before = client.get(url + "/export/preview", params={"audience": audience})
        assert before.status_code == 200, before.text
        assert before.json()["generation"]["status"] == expected, before.text
        if expected == "empty":
            assert before.json()["views"]["document"] is None
        for fmt in ("md", "docx"):
            blocked = client.get(url + "/export", params={"audience": audience, "format": fmt})
            assert (
                blocked.status_code == 409
                and blocked.json()["error"]["code"] == "DOCUMENT_NOT_CURRENT"
            )
    with (
        patch.object(ai_document_jobs, "write_document", side_effect=_write_document) as writer,
        patch.object(ai_document_jobs._pool, "submit", side_effect=lambda fn, *args: fn(*args)),
    ):
        response = client.post(url + "/documents/generate", json={"phase": "draft"})
        assert response.status_code == 202, response.text
        assert writer.call_count == 2
        captures = {call.args[0]["audience"]: call.args[0] for call in writer.call_args_list}
        assert set(captures) == {"customer", "internal"}
    for audience in captures:
        preview = client.get(url + "/export/preview", params={"audience": audience})
        assert preview.status_code == 200, preview.text
        assert preview.json()["generation"]["status"] == "ready", preview.text
    return captures
