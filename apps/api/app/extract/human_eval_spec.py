from __future__ import annotations

from pathlib import Path

DEFAULT_CASES = Path(__file__).parent / "data" / "decision_human_eval_cases.jsonl"
DEFAULT_TASKS = [
    "is_requirement",
    "content_type",
    "req_type",
    "terminal",
    "role",
    "granularity",
]

TASK_LABELS = {
    "is_requirement": "是否需求",
    "content_type": "内容类型",
    "req_type": "需求类型",
    "terminal": "终端",
    "role": "角色",
    "granularity": "粒度",
}

DISPLAY_VALUES = {
    "is_requirement": {True: "是", False: "否"},
    "content_type": {
        "functional": "功能需求",
        "service_item": "服务项目",
        "quote": "报价/工时",
        "company_info": "公司信息",
        "heading": "标题/模块名",
        "unclear": "无法判断",
    },
    "req_type": {
        "functional": "功能需求",
        "nfr": "非功能需求",
        "exclusion": "排除项",
        "data": "数据需求",
        "unclear": "无法判断",
    },
    "terminal": {
        "mini_program": "小程序",
        "app": "APP",
        "h5": "H5",
        "pc_backend": "PC后台",
        "multiple": "多终端",
        "unknown": "未知",
    },
    "role": {
        "user": "用户",
        "admin": "管理员",
        "merchant": "商家",
        "employee": "员工",
        "other": "其他",
        "unknown": "未知",
    },
    "granularity": {
        "fine": "合适",
        "coarse": "偏粗",
        "too_coarse": "过粗",
    },
}

SCORE_VALUES = {"正确": 1.0, "部分正确": 0.5, "错误": 0.0}
SCORE_OPTIONS = '"正确,部分正确,错误,无法判断"'

HEADERS = ["序号", "来源", "来源类型", "原文", "上下文"]
for task in DEFAULT_TASKS:
    label = TASK_LABELS[task]
    HEADERS.extend([f"{label}_模型", f"{label}_置信度", f"{label}_评分", f"{label}_正确标签"])
HEADERS.append("备注")
