"""把 Clause 改写成可观察的行为陈述。"""

from __future__ import annotations

import re

from app.extract.canonical_lexicon import (
    _clean_label,
    _has_action,
    _is_field_list,
    _is_long_prose,
    _is_short_label,
    _strip_support,
    action_of,
)
from app.extract.canonical_split import Clause


def _behavior_variant(clause: Clause) -> tuple[str, str] | None:
    if clause.variants and clause.note:
        note = clause.note.strip(" ：:")
        if re.search(r"设置|配置|管理", note):
            return f"管理{note}", "value_list_admin"
        if re.search(r"服务标识|消息入口|状态标签|功能入口|页面|区域", note):
            return f"展示{note}", "value_list_display"
        return f"查看{note}", "value_list_view"


def _behavior_noun_verb(text: str) -> tuple[str, str] | None:
    noun_verb = re.match(
        r"^(?P<obj>.{2,60}?)(?P<verb>展示|显示|查询|统计|报表|列表|记录|详情|页面|页)$",
        text,
    )
    if noun_verb and not re.match(r"^(?:查看|查询|展示|显示|访问|进入)", text):
        obj = noun_verb.group("obj").strip()
        verb = noun_verb.group("verb")
        if verb in {"展示", "显示"}:
            return f"展示{obj}", "noun_display"
        if verb in {"页面", "页"}:
            return f"访问{obj}{verb}", "noun_page"
        return f"查看{obj}{verb}", "noun_query"


def _behavior_suffix(text: str) -> tuple[str, str] | None:
    if _is_field_list(text):
        return "", "field_list"
    if _is_long_prose(text):
        return "", "prose"
    if re.search(r"(?:页面|页|界面|模块)$", text):
        return f"访问{text}", "page_to_visit"
    if re.search(r"(?:列表|记录|明细|详情|报表|统计|看板|数据)$", text):
        return f"查看{text}", "list_to_view"
    if re.search(r"按钮$", text):
        label = re.sub(r"按钮$", "", text)
        action = action_of(label)
        return (
            label if action else f"点击{text}"
        ), "button_to_action" if action else "button_to_click"
    suffixes = {
        "输入框": (f"输入{re.sub(r'输入框$', '', text)}", "input_to_type"),
        "弹窗": (f"打开{text}", "dialog_to_open"),
        "窗口": (f"打开{text}", "dialog_to_open"),
        "对话框": (f"打开{text}", "dialog_to_open"),
        "设置": (text, "management_label"),
        "配置": (text, "management_label"),
        "管理": (text, "management_label"),
        "维护": (text, "management_label"),
        "输入": (f"输入{text[:-2]}", "input_suffix"),
        "展示": (f"展示{text[:-2]}", "display_suffix"),
        "筛选": (f"使用{text}", "filter_label"),
    }
    for suffix, result in suffixes.items():
        if text.endswith(suffix):
            return result
    if re.search(r"功能$", text):
        label = text[:-2]
        action = action_of(label)
        return (label if action else ""), "function_label"
    if _is_short_label(text):
        return "", "ui_label"
    return "", "no_behavior"


def behavior_of(clause: Clause) -> tuple[str, str]:
    """Return (behavior, note).  Empty behavior means not a usable atom."""
    text = _strip_support(clause.text.strip(" ，,；;。"))
    text = _clean_label(text)
    text = re.sub(r"^(查看|查询|展示|显示|新增|修改|删除|编辑)(?:\1)+", r"\1", text)
    if not text:
        return "", "empty"
    variant = _behavior_variant(clause)
    if variant is not None:
        return variant
    noun_verb = _behavior_noun_verb(text)
    if noun_verb is not None and not re.match(r"^(?:查看|查询|展示|显示|访问|进入)", text):
        return noun_verb
    if _has_action(text):
        return text, ""
    return _behavior_suffix(text) or ("", "no_behavior")
