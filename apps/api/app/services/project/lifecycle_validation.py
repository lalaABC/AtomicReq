"""项目阶段的校验与规范：创建、更新与从方案实例化共用。"""

from __future__ import annotations

from app.core.errors import bad_request
from app.models.source import ALLOWED_PROJECT_STAGES, PROJECT_STAGES


def _validate_project_stage(stage: str) -> str:
    cleaned = (stage or "").strip()
    if cleaned not in ALLOWED_PROJECT_STAGES:
        raise bad_request(
            "INVALID_PROJECT_STAGE",
            f"无效的项目阶段: {stage}（允许: {', '.join(PROJECT_STAGES)}）",
        )
    return cleaned


def _normalize_department(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None
