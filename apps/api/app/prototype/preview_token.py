"""预览 cookie 的签发与校验。

AtomicReq 的 API 用 Bearer token，但 `<iframe>` 和 `StaticFiles` 带不上
Authorization 头。这里给预览发一个短时、只读用途的 HttpOnly cookie：
- 只含 prototype_id/tenant_id/user_id/type；每次预览请求重新校验当前用户与父项目权限；
- 只被 `/prototype-viewer`、`/prototype-admin`、`/prototype-files` 校验；
- 30 分钟过期，SameSite=Lax，JS 不可读。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.security import ALGORITHM

COOKIE_NAME = "prototype_preview"
TOKEN_TYPE = "prototype_preview"


def issue_preview_token(prototype_id: str, tenant_id: str, user_id: str | None = None) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": f"prototype:{prototype_id}",
        "prototype_id": prototype_id,
        "tenant_id": tenant_id,
        "user_id": user_id or "",
        "type": TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.PROTOTYPE_PREVIEW_COOKIE_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def verify_preview_token(token: str | None) -> dict | None:
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None
    if payload.get("type") != TOKEN_TYPE:
        return None
    if not isinstance(payload.get("prototype_id"), str) or not isinstance(
        payload.get("tenant_id"), str
    ):
        return None
    return payload
