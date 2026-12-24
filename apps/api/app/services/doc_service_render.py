from typing import Any

from app.core.errors import bad_request
from app.services.common import normalize_acceptance


def render_markdown(rendered: dict[str, Any]) -> str:
    if "document" in rendered:
        return rendered["document"]["copy_text"]
    if rendered["template"].get("kind") == "requirement_spec":
        raise bad_request("DOCUMENT_NOT_GENERATED", "尚无可供导出的需求文档。")
    return _other_template_markdown(rendered)


def _other_template_markdown(rendered: dict[str, Any]) -> str:
    project = rendered["project"]
    template = rendered["template"]
    lines = [
        f"# {project['name']} · {template['name']}",
        "",
        f"> 项目编号：{project['code']}　行业：{project.get('industry') or '—'}　"
        f"地区：{project.get('region') or '—'}",
        f"> 生成时间：{rendered['generated_at']}",
        "",
        "## 项目信息",
        "",
        f"- 项目：{project['name']}（{project['code']}）",
        f"- 阶段：{project.get('stage') or '—'}",
        f"- 基线：{rendered.get('baseline') or '未绑定'}",
        "",
    ]
    if rendered.get("quote_observations"):
        lines.extend(["## 报价证据", ""])
        for quote in rendered["quote_observations"]:
            lines.append(f"- {quote['raw_text']}")
        lines.append("")

    lines.extend(["## 需求范围", ""])
    for section in rendered["sections"]:
        requirement = section["requirement"]
        atom = section.get("atom") or {}
        version = section.get("atom_version") or {}
        statement_text = version.get("statement") or requirement.get("description") or "—"
        lines.extend(
            [
                f"### {section['title']}",
                "",
                (
                    f"- 原子：{atom.get('code', '—')} v{version.get('semver', '—')}"
                    if atom
                    else f"- 来源：库外共创（{requirement.get('custom_module_path') or '未分类'}）"
                ),
                f"- 优先级：{requirement.get('priority') or '—'}　"
                f"角色：{requirement.get('role') or '—'}"
                f"　终端：{requirement.get('terminal') or '—'}",
                f"- 工时合计：{requirement.get('estimate_total', 0)}",
                "",
                f"**需求描述**：{statement_text}",
                "",
            ]
        )
        rules = version.get("rules") or []
        if rules:
            lines.append("**业务规则**：")
            lines.extend(f"- {rule}" for rule in rules)
            lines.append("")
        exclusions = list(version.get("exclusions") or []) + list(
            requirement.get("exclusions") or []
        )
        if exclusions:
            lines.append("**排除项**：")
            lines.extend(f"- {item}" for item in exclusions)
            lines.append("")
        acceptance = normalize_acceptance(section.get("acceptance"))
        if acceptance:
            lines.append("**验收准则**：")
            for item in acceptance:
                lines.append(
                    f"{item['seq']}. {item['scenario']}　"
                    f"前提：{item.get('given') or '—'}　"
                    f"动作：{item.get('when') or '—'}　"
                    f"预期：{item.get('then') or '—'}"
                )
            lines.append("")
        cases = section.get("test_cases") or []
        if cases:
            lines.append("**测试用例**：")
            lines.append("")
            lines.append("| 编号 | 标题 | 前置 | 步骤 | 预期 | 状态 |")
            lines.append("|---|---|---|---|---|---|")
            for case in cases:
                lines.append(
                    f"| {case['code']} | {case['title']} | {case.get('preconditions') or '—'} | "
                    f"{' / '.join(map(str, case.get('steps') or [])) or '—'} | "
                    f"{' / '.join(map(str, case.get('expected') or [])) or '—'} | "
                    f"{case.get('review_status')} |"
                )
            lines.append("")
    return "\n".join(lines).strip() + "\n"
