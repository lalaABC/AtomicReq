"""资产维护 AI 助手接口路由（仅管理员与具备资产维护权限成员可访问）。"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.actor import ActorDep, SessionDep
from app.services import ai_asset_copilot_service

router = APIRouter(prefix="/asset-copilot", tags=["asset-copilot"])


class CopilotHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=4000)


class AssetCopilotChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[CopilotHistoryItem] = Field(default_factory=list, max_length=10)
    section: str = Field(default="", max_length=64)
    active_label: str = Field(default="", max_length=200)


@router.get("/summary")
def get_asset_copilot_summary(session: SessionDep, actor: ActorDep) -> dict:
    """获取当前租户四库盘点及待入库统计摘要。"""
    return ai_asset_copilot_service.get_summary(session, actor)


@router.post("/chat")
def chat_with_asset_copilot(
    payload: AssetCopilotChatRequest,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    """向资产维护 AI 助手发起结合真实库内上下文的对话。"""
    return ai_asset_copilot_service.run_chat(
        session,
        actor,
        message=payload.message,
        history=[{"role": item.role, "text": item.text} for item in payload.history],
        section=payload.section,
        active_label=payload.active_label,
    )
