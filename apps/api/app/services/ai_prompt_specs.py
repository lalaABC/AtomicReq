"""提示词元信息与保存前的内容校验。

菜单里改提示词是生产配置变更：保存前必须挡住会让智能体整轮跑挂的内容。
"""

from __future__ import annotations

import re

from app.services.ai_config_validation import ConfigError

MAX_PROMPT_CHARS = 20000

PROMPT_META: dict[str, dict[str, str]] = {
    "requirement": {
        "agentName": "需求装配智能体",
        "title": "需求沟通与装配规范",
        "scope": "Tab 1 AI 需求沟通 · 追问话术与库外共创",
    },
    "system": {
        "agentName": "原型规划智能体",
        "title": "原型信息结构规划规范",
        "scope": "Tab 3 前后端与大屏信息结构规划及规格解析",
    },
    "prototype-mobile": {
        "agentName": "移动端原型智能体",
        "title": "移动端页面生成与修订规范",
        "scope": "Tab 3 移动端 / 小程序高保真页面生成与局部重绘（M##）",
    },
    "prototype-admin": {
        "agentName": "PC 管理后台原型智能体",
        "title": "PC 管理后台页面生成与修订规范",
        "scope": "Tab 3 PC 管理后台页面生成与局部重绘（A##）",
    },
    "prototype-screen": {
        "agentName": "数据大屏原型智能体",
        "title": "数据大屏驾驶舱生成与修订规范",
        "scope": "Tab 3 数据大屏驾驶舱生成与局部重绘（C##）",
    },
    "requirement-document": {
        "agentName": "需求文档智能体",
        "title": "需求方案文档撰写规范",
        "scope": "项目需求文档 · 依据需求和原型走查结果撰写两版方案",
    },
    "growth": {
        "agentName": "资产成长智能体",
        "title": "脱敏抽取与入库待审规范",
        "scope": "项目定稿批准后抽取可复用资产与 ROI 测算",
    },
    "asset-copilot": {
        "agentName": "资产维护助手",
        "title": "标准资产库治理与查重对话规范",
        "scope": "管理员 / 资产维护人员日常巡检、查重与草稿沉淀",
    },
    "closure-review": {
        "agentName": "闭环审核智能体",
        "title": "方案闭环审核规范",
        "scope": "项目定稿前的需求闭环审核与复审",
    },
    "estimate": {
        "agentName": "工时估算智能体",
        "title": "五岗位工时估算规范",
        "scope": "库外共创功能的五岗位预估工时",
    },
}

# 模型不知道提交工具的名字就不会调用工具，整轮运行直接失败，所以这四条必须保留。
PROMPT_ANCHORS: dict[str, tuple[str, ...]] = {
    "estimate": ("submit_estimate",),
    "growth": ("submit_growth_draft",),
    "closure-review": ("submit_closure_review",),
    "requirement-document": ("submit_requirement_document",),
}

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def prompt_meta(prompt_id: str) -> dict[str, str]:
    return PROMPT_META.get(prompt_id, {})


def validate_prompt_content(prompt_id: str, content: str) -> str:
    """返回可直接落盘的正文；不合规直接报错，不落盘。"""
    if prompt_id not in PROMPT_META:
        raise ConfigError(f"未知的提示词：{prompt_id}")
    text = str(content or "").strip()
    if not text:
        raise ConfigError("提示词规范内容不能为空")
    if len(text) > MAX_PROMPT_CHARS:
        raise ConfigError(f"提示词规范不能超过 {MAX_PROMPT_CHARS} 字，当前 {len(text)} 字")
    if _CONTROL_CHARS.search(text):
        raise ConfigError("提示词规范含控制字符，请检查是否粘贴了异常内容")
    for anchor in PROMPT_ANCHORS.get(prompt_id, ()):
        if anchor not in text:
            raise ConfigError(f"提示词规范必须保留提交工具名 {anchor}，否则智能体不会提交结果")
    return text + "\n"
