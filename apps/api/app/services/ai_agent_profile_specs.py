"""各专职智能体的档案、工具清单与继承关系静态数据。"""

from __future__ import annotations

from typing import Any

AGENT_PROFILES: tuple[dict[str, Any], ...] = (
    {
        "id": "requirement-agent",
        "name": "需求装配智能体",
        "scope": "Tab 1 AI 需求沟通、追问与需求包装配",
        "defaultThinkingFallback": "medium",
        "pipelineOrder": 1,
        "pipelineStage": "需求阶段",
        "promptId": "requirement",
    },
    {
        "id": "prototype-agent",
        "name": "原型规划智能体",
        "scope": "Tab 3 前后端与大屏信息结构规划及规格解析",
        "defaultThinkingFallback": "medium",
        "pipelineOrder": 2,
        "pipelineStage": "原型阶段",
        "promptId": "system",
    },
    {
        "id": "prototype-mobile-agent",
        "name": "移动端原型智能体",
        "scope": "Tab 3 移动端 / 小程序页面生成与局部修订（M##）",
        "defaultThinkingFallback": "low",
        "pipelineOrder": 3,
        "pipelineStage": "原型阶段",
        "promptId": "prototype-mobile",
    },
    {
        "id": "prototype-admin-agent",
        "name": "PC 管理后台原型智能体",
        "scope": "Tab 3 PC 管理后台页面生成与局部修订（A##），预留 JSON Runner",
        "defaultThinkingFallback": "low",
        "pipelineOrder": 4,
        "pipelineStage": "原型阶段",
        "promptId": "prototype-admin",
    },
    {
        "id": "prototype-screen-agent",
        "name": "数据大屏原型智能体",
        "scope": "Tab 3 数据大屏驾驶舱生成与局部修订（C##）",
        "defaultThinkingFallback": "low",
        "pipelineOrder": 5,
        "pipelineStage": "原型阶段",
        "promptId": "prototype-screen",
    },
    {
        "id": "requirement-document-agent",
        "name": "需求文档智能体",
        "scope": "客户交付版与内部评审版需求文档撰写",
        "defaultThinkingFallback": "medium",
        "pipelineOrder": 6,
        "pipelineStage": "文档与审核",
        "promptId": "requirement-document",
    },
    {
        "id": "closure-review-agent",
        "name": "闭环审核智能体",
        "scope": "需求、流程与原型跨端一致性闭环审核",
        "defaultThinkingFallback": "medium",
        "pipelineOrder": 7,
        "pipelineStage": "文档与审核",
        "promptId": "closure-review",
    },
    {
        "id": "estimate-agent",
        "name": "工时估算智能体",
        "scope": "单功能五岗位工作量估算与依据生成",
        "defaultThinkingFallback": "low",
        "pipelineOrder": 8,
        "pipelineStage": "估算与资产",
        "promptId": "estimate",
    },
    {
        "id": "growth-agent",
        "name": "资产成长智能体",
        "scope": "定稿项目脱敏抽取与可复用资产入库评估",
        "defaultThinkingFallback": "medium",
        "pipelineOrder": 9,
        "pipelineStage": "估算与资产",
        "promptId": "growth",
        "extraPromptIds": ["asset-copilot"],
    },
)


def _page_writer_tools(read_description: str) -> tuple[dict[str, Any], ...]:
    return (
        {
            "name": "read",
            "label": "读取视觉规范",
            "kind": "只读",
            "required": False,
            "description": read_description,
        },
        {
            "name": "write_page",
            "label": "写入单页 HTML",
            "kind": "写入",
            "required": True,
            "description": "落盘单页 HTML，自动内联共享主题与 ProtoKit 组件。",
        },
        {
            "name": "read_page",
            "label": "读取页面源码",
            "kind": "只读",
            "required": False,
            "description": "局部修改前读取目标页源码与共享组件手册。",
        },
        {
            "name": "revise_page",
            "label": "整页局部修订",
            "kind": "写入",
            "required": True,
            "description": "写回修订后的完整单页 HTML。",
        },
        {
            "name": "revise_region",
            "label": "精准替换区块",
            "kind": "写入",
            "required": False,
            "description": "仅替换目标 data-region 区块，其余内容保持不变。",
        },
    )


AGENT_TOOLS: dict[str, tuple[dict[str, Any], ...]] = {
    "requirement-agent": (
        {
            "name": "search_standard_assets",
            "label": "检索标准资产",
            "kind": "只读",
            "required": False,
            "description": "按关键词查 L1 方案、L2 模块与 L3 标准功能，先查后复用。",
        },
        {
            "name": "get_asset_detail",
            "label": "展开资产详情",
            "kind": "只读",
            "required": False,
            "description": "查看指定方案、模块或功能的规则、工时与验收要点。",
        },
        {
            "name": "get_atom_dependencies",
            "label": "查询功能依赖",
            "kind": "只读",
            "required": False,
            "description": "一次查询最多 10 个标准功能的必要、推荐或互斥依赖。",
        },
        {
            "name": "inspect_project_scope",
            "label": "查项目范围",
            "kind": "只读",
            "required": False,
            "description": "查看已纳入需求、未采纳候选与启用规则，避免重复提议。",
        },
        {
            "name": "read_project_memories",
            "label": "查项目记忆",
            "kind": "只读",
            "required": False,
            "description": "按需读取已生效档案、决策、范围红线与豁免原文。",
        },
        {
            "name": "submit_requirement_analysis",
            "label": "提交装配方案",
            "kind": "提交",
            "required": True,
            "description": "提交本轮澄清问题（clarify）或系统功能清单与流程（assemble）。",
        },
    ),
    "prototype-agent": (
        {
            "name": "read",
            "label": "读取技能文件",
            "kind": "只读",
            "required": False,
            "description": "按需读取当前智能体名下的 Skill 文件。",
        },
        {
            "name": "detect_endpoints",
            "label": "识别业务端",
            "kind": "只读",
            "required": False,
            "description": "按需求文本推断涉及端（admin / mobile / screen）并列假设。",
        },
        {
            "name": "plan_check",
            "label": "校验页面规划",
            "kind": "校验",
            "required": True,
            "description": "校验页面编号、端归属、模块与跨页共用组件清单。",
        },
        {
            "name": "inspect_project",
            "label": "读取已有原型",
            "kind": "只读",
            "required": False,
            "description": "获取当前项目原型的路由、导航分组与主题摘要。",
        },
        {
            "name": "read_project_memories",
            "label": "查项目红线",
            "kind": "只读",
            "required": False,
            "description": "读取项目档案、范围红线（不做项）与已知悉豁免。",
        },
        {
            "name": "list_projects",
            "label": "列出历史原型",
            "kind": "只读",
            "required": False,
            "description": "查询当前项目下已生成的原型列表。",
        },
        {
            "name": "parse_spec",
            "label": "解析规格 PDF",
            "kind": "只读",
            "required": False,
            "description": "从规格说明书 PDF 提取页面结构摘要。",
        },
        {
            "name": "write_theme",
            "label": "写入共享主题",
            "kind": "写入",
            "required": False,
            "description": "落盘项目统一视觉变量与基础样式（theme.css）。",
        },
        {
            "name": "write_components",
            "label": "写入共用组件",
            "kind": "写入",
            "required": False,
            "description": "落盘共享演示数据与 window.ProtoKit 公共组件包。",
        },
        {
            "name": "package_project",
            "label": "打包离线原型",
            "kind": "写入",
            "required": False,
            "description": "打包生成可本地浏览的离线 ZIP 原型包。",
        },
    ),
    "prototype-mobile-agent": _page_writer_tools("按需读取本端 ui-mobile 及共用媒体参考。"),
    "prototype-admin-agent": _page_writer_tools("按需读取本端 ui-admin 及共用媒体参考。"),
    "prototype-screen-agent": _page_writer_tools("按需读取本端 ui-screen 及共用媒体参考。"),
    "requirement-document-agent": (
        {
            "name": "submit_requirement_document",
            "label": "提交需求文档",
            "kind": "提交",
            "required": True,
            "description": "按固定十章结构提交客户版/内部版 Markdown 文档载荷。",
        },
    ),
    "closure-review-agent": (
        {
            "name": "submit_closure_review",
            "label": "提交闭环结论",
            "kind": "提交",
            "required": True,
            "description": "提交终判（closed/gaps/insufficient）、问题清单与建议答案。",
        },
    ),
    "estimate-agent": (
        {
            "name": "submit_estimate",
            "label": "提交五维工时",
            "kind": "提交",
            "required": True,
            "description": "提交单条功能的产品/设计/前端/后端/测试工时与依据。",
        },
    ),
    "growth-agent": (
        {
            "name": "submit_growth_draft",
            "label": "提交资产草案",
            "kind": "提交",
            "required": True,
            "description": "提交脱敏标准资产或变体草案，进入人工复核。",
        },
        {
            "name": "submit_asset_advice",
            "label": "提交资产维护建议",
            "kind": "提交",
            "required": True,
            "description": "资产维护助手返回核查结论、真实引用与入库草案种子。",
        },
    ),
}

KNOWN_AGENT_IDS: frozenset[str] = frozenset(item["id"] for item in AGENT_PROFILES)
AGENT_NAMES: dict[str, str] = {item["id"]: item["name"] for item in AGENT_PROFILES}

# 分端原型子智能体未单独设置覆盖时，先回退到原型规划智能体（prototype-agent），再回退全局默认。
AGENT_FALLBACK_PARENT: dict[str, str] = {
    "prototype-mobile-agent": "prototype-agent",
    "prototype-admin-agent": "prototype-agent",
    "prototype-screen-agent": "prototype-agent",
}
