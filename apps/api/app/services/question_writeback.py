"""结构化澄清问题答案的解析与项目属性写回。

问题带 kind=endpoints / tech_stack 时，前端按固定预设渲染选择器并提交
可读答案（endpoints: 「A、B」；tech_stack: 「后端：A；客户端：B；管理端：C」），
答复保存后把对应值同步写回 Project.endpoints / Project.tech_stack。
"""

from __future__ import annotations

import re

from app.schemas.atom import ProjectUpdate

_ENDPOINT_SPLIT = re.compile(r"[、,，;；\n]+")
_TECH_SPLIT = re.compile(r"[;；\n]+")
_TECH_GROUP_KEYS = ("后端", "客户端", "管理端")
_FIELDS_KEY_MAP = {"项目名称": "name", "所属行业": "industry"}


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        cleaned = value.strip()
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def parse_endpoints_answer(answer: str) -> list[str]:
    """把「PC Web 管理后台、微信小程序」这类可读答案拆成端点列表。"""
    return _dedupe(_ENDPOINT_SPLIT.split(answer or ""))


def parse_tech_stack_answer(answer: str) -> list[str]:
    """把「后端：PHP；客户端：Uni-app；管理端：Vue 3」拆成技术栈扁平列表。"""
    values: list[str] = []
    for part in _TECH_SPLIT.split(answer or ""):
        piece = part.strip()
        if not piece:
            continue
        pair = re.split(r"[：:]", piece, maxsplit=1)
        if len(pair) == 2 and pair[0].strip() in _TECH_GROUP_KEYS:
            values.append(pair[1].strip())
        else:
            values.append(piece)
    return _dedupe(values)


def parse_fields_answer(answer: str) -> ProjectUpdate | None:
    """把「项目名称：X；客户名称：Y；所属行业：Z」拆成项目信息更新载荷。

    客户名称不是项目列，只留在答案与决策记忆里；名称 / 行业写回项目属性。
    """
    values: dict[str, str] = {}
    for part in _TECH_SPLIT.split(answer or ""):
        pair = re.split(r"[：:]", part.strip(), maxsplit=1)
        if len(pair) != 2:
            continue
        key = pair[0].strip()
        if key in _FIELDS_KEY_MAP:
            values[_FIELDS_KEY_MAP[key]] = pair[1].strip()
    name = values.get("name")
    industry = values.get("industry")
    if not name and not industry:
        return None
    return ProjectUpdate(name=name, industry=industry)


def structured_project_update(kind: str, answer: str) -> ProjectUpdate | None:
    """按问题形态生成项目属性更新载荷；普通问题或解析不到有效值时返回 None。"""
    if kind == "endpoints":
        endpoints = parse_endpoints_answer(answer)
        return ProjectUpdate(endpoints=endpoints) if endpoints else None
    if kind == "tech_stack":
        tech_stack = parse_tech_stack_answer(answer)
        return ProjectUpdate(tech_stack=tech_stack) if tech_stack else None
    if kind == "fields":
        return parse_fields_answer(answer)
    return None
