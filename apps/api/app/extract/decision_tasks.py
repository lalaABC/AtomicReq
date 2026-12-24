from __future__ import annotations

from typing import Any

TASKS: dict[str, dict[str, Any]] = {
    "is_requirement": {
        "type": "noul",
        "instructions": (
            "这句话是否描述了一个可交付的软件功能需求，而不是报价、工时、服务项、"
            "公司信息、联系方式、纯标题或过程描述？"
        ),
    },
    "content_type": {
        "type": "choice",
        "instructions": "这句话属于哪一类？信息不足时选 unclear。",
        "criteria": {
            "functional": "软件功能需求",
            "service_item": "设计、测试、部署、培训等人力服务项",
            "quote": "报价、工时、价格、付款条款",
            "company_info": "公司介绍、联系方式、售后条款",
            "heading": "纯标题或模块名",
            "unclear": "无法判断",
        },
    },
    "req_type": {
        "type": "choice",
        "instructions": "如果是软件需求，它主要属于哪一类？",
        "criteria": {
            "functional": "业务功能需求",
            "nfr": "性能、安全、权限、兼容性、可用性等非功能需求",
            "exclusion": "明确排除、不支持或禁止的范围",
            "data": "导入、导出、报表、统计等数据需求",
            "unclear": "无法判断",
        },
    },
    "terminal": {
        "type": "choice",
        "instructions": "这句话主要涉及哪个终端？没有明确时选 unknown。",
        "criteria": {
            "mini_program": "微信小程序",
            "app": "原生或混合 APP",
            "h5": "H5 网页",
            "pc_backend": "PC 管理后台",
            "multiple": "明确涉及多个终端",
            "unknown": "未提及或无法判断",
        },
    },
    "role": {
        "type": "choice",
        "instructions": "这句话主要面向哪个角色？没有明确时选 unknown。",
        "criteria": {
            "user": "普通用户、买家、会员、患者等 C 端角色",
            "admin": "管理员、运营、审核员等管理角色",
            "merchant": "商家、门店、供应商等 B 端经营者",
            "employee": "员工、教师、医生等内部业务人员",
            "other": "其他明确角色",
            "unknown": "未提及或无法判断",
        },
    },
    "modality": {
        "type": "choice",
        "instructions": "原文对这项能力的要求强度是什么？",
        "criteria": {
            "must": "必须实现",
            "should": "应该实现",
            "may": "可以选择实现",
            "unknown": "没有明确强度或包含待定信息",
        },
    },
    "granularity": {
        "type": "score",
        "instructions": "作为一条原子需求，它的粒度如何？",
        "criteria": ["合适", "偏粗，需要拆分", "过粗，只是模块标题或过程描述"],
    },
    "multiple_behaviors": {
        "type": "noul",
        "instructions": "这句话是否包含多个可以独立验收的行为，应该拆分？",
    },
}

GRANULARITY_LABELS = ("fine", "coarse", "too_coarse")


def build_questions(task_names: list[str]) -> dict[str, dict[str, Any]]:
    questions: dict[str, dict[str, Any]] = {}
    for name in task_names:
        task = TASKS[name]
        question: dict[str, Any] = {
            "type": task["type"],
            "instructions": task["instructions"],
        }
        if "criteria" in task:
            question["criteria"] = task["criteria"]
        questions[name] = question
    return questions


def parse_answer(task_name: str, answer: dict[str, Any], *, threshold: float = 0.5) -> Any:
    task_type = TASKS[task_name]["type"]
    if task_type == "noul":
        value = float(answer.get("noul") or 0.0)
        return {"value": value >= threshold, "probability": value}
    if task_type == "choice":
        return {
            "value": answer.get("choice") or "unclear",
            "confidence": float(answer.get("confidence") or 0.0),
            "probabilities": answer.get("probabilities") or {},
        }
    if task_type == "score":
        probabilities = answer.get("probabilities") or {}
        if probabilities:
            best = max(probabilities.items(), key=lambda item: float(item[1]))
            index = int(best[0])
        else:
            index = int(round(float(answer.get("score") or 0.0)))
        index = max(0, min(index, len(GRANULARITY_LABELS) - 1))
        return {
            "value": GRANULARITY_LABELS[index],
            "confidence": float(answer.get("confidence") or 0.0),
            "probabilities": probabilities,
        }
    raise ValueError(f"unsupported task type: {task_type}")
