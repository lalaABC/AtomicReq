"""AI 配置路由共用的权限校验、审计与响应整理辅助。

单独成模块，避免主路由文件继续变长；行为与原实现保持一致。
"""

from __future__ import annotations

from typing import Any

from app.core.errors import bad_request, forbidden
from app.services import ai_prompt_specs


def _require_admin(actor) -> None:
    if actor.role != "admin":
        raise forbidden("ADMIN_REQUIRED", "只有管理员可以修改智能体配置")


def _require_ai_hub(actor) -> None:
    if actor.role != "admin" and not actor.has_permission("ai_hub.manage"):
        raise forbidden("AI_HUB_REQUIRED", "查看智能体提示词与技能需要管理员或「智能体中心」权限")


def _require_known_prompt(prompt_id: str) -> None:
    if not ai_prompt_specs.prompt_meta(prompt_id):
        raise bad_request("AGENT_CONFIG_ERROR", f"未知的提示词：{prompt_id}")


def _prompt_state(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "versionId": item["versionId"],
        "sha256": item["sha256"],
        "charCount": item["charCount"],
        "hasDraft": item["draft"] is not None,
    }


def _unwrap(result: dict[str, Any]) -> Any:
    if result.get("ok") is False:
        raise bad_request("AGENT_CONFIG_ERROR", str(result.get("error") or "配置无效"))
    if "data" in result:
        return result["data"]
    return result
