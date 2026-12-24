"""为服务端确定性预检缺口生成严格收敛（不增范围）的一键可选口径。"""

from __future__ import annotations

from typing import Any


def _project_endpoints(scope: dict[str, Any]) -> list[str]:
    project = scope.get("project") if isinstance(scope, dict) else None
    raw = project.get("endpoints") if isinstance(project, dict) else None
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if isinstance(item, str) and item.strip()]


def terminal_answers(scope: dict[str, Any]) -> list[str]:
    endpoints = _project_endpoints(scope)
    if endpoints:
        joined = " / ".join(endpoints)
        answers = [f"本项功能统一落在项目已确认端点（{joined}）上使用，不新增其他业务端。"]
        if len(endpoints) > 1:
            answers.append(f"本项功能仅在「{endpoints[0]}」端提供，其他端不重复开发。")
        return answers
    return [
        "本项功能统一落在项目已确认的主要客户访问端使用，不新增管理后台或其他端。",
        "本项功能统一落在 PC 管理后台使用，仅内部人员操作。",
    ]


def role_answers() -> list[str]:
    return [
        "由终端用户/公开访客直接使用，免登录访问，不新增复杂角色权限。",
        "由项目已有的内部运营/管理员角色操作，沿用现有角色权限体系。",
    ]


def page_answers() -> list[str]:
    return [
        "归入当前项目主页面内集中展示与交互，不新增独立子页面。",
        "归入对应业务模块的现有详情页或列表页内承接，不新增额外导航层级。",
    ]


def dependency_answers() -> list[str]:
    return [
        "本期不开发该外部后台能力，相关内容改为静态配置或人工维护后发布生效。",
        "仅保留前端既有交互展示，该后台依赖明确列为本期不包含项（二期另行评估）。",
    ]


def acceptance_answers(scope: dict[str, Any]) -> list[str]:
    endpoints = _project_endpoints(scope)
    carrier = "、".join(endpoints) if endpoints else "已确认终端"
    return [
        f"在{carrier}正常打开并操作当前功能，页面按客户上线前提供的资料完整展示、无白屏错位，核心交互可正常触发。",
        f"在主流手机与电脑浏览器打开{carrier}核对每项展示与跳转路径，与确认口径一致、无报错即视为验收通过。",
        "涉及数据更新时，按约定方式更新配置或提交保存后刷新页面，最新内容立即准确生效且异常场景有明确提示。",
    ]


def open_question_answers() -> list[str]:
    return [
        "未明确项均按当前最小范围（不新增额外功能与工时）的常规口径执行，后续若需扩展另行评估。",
        "已与客户线下口头确认按现有方案初稿口径执行，进入下一步原型确认。",
    ]
