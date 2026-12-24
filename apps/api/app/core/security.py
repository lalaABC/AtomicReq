import hashlib
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

ALGORITHM = "HS256"
_password_hash = PasswordHash.recommended()

# 密码指纹 claim：派生自用户当前 hashed_password。
# 管理员重置密码 → hashed_password 变化 → 指纹失配 → 该成员的旧令牌立即失效。
# 纯无状态实现，不需要会话表，也不需要任何数据库迁移。
PASSWORD_FINGERPRINT_CLAIM = "pwd"
PASSWORD_FINGERPRINT_LENGTH = 16


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return _password_hash.verify(password, hashed_password)


def password_fingerprint(hashed_password: str) -> str:
    """由已存储的密码哈希派生的稳定指纹（16 位十六进制）。

    只用于令牌一致性比对：密码被重置后哈希必然变化，指纹随之变化。
    """
    return hashlib.sha256(hashed_password.encode("utf-8")).hexdigest()[:PASSWORD_FINGERPRINT_LENGTH]


def create_access_token(
    *, user_id: str, tenant_id: str, role: str, hashed_password: str | None = None
) -> str:
    """签发访问令牌。

    传入 hashed_password 时，令牌携带由其派生的密码指纹 claim（``pwd``）：
    密码被重置后指纹失配，该成员的旧令牌立即失效（无需数据库迁移）。

    不传 hashed_password（默认）时不写入该 claim，与本改动之前签发的令牌保持兼容。
    """
    expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "exp": expire,
    }
    if hashed_password:
        payload[PASSWORD_FINGERPRINT_CLAIM] = password_fingerprint(hashed_password)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
