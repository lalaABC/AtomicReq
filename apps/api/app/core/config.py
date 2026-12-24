from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "AtomicReq"
    ENVIRONMENT: str = "local"
    # 连接串必须在自己的 .env 里配全（含账号密码）；这里只留无凭据的占位，
    # 库名保留是为了让测试库护栏能识别出「应用主库」这个名字。
    DATABASE_URL: str = "postgresql+psycopg://localhost:5432/atomicreq"
    AUTO_CREATE_TABLES: bool = True
    SECRET_KEY: str = "change-me-in-env"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    AUTH_MODE: str = "jwt"  # jwt | dev
    RLS_ENABLED: bool = False

    DEFAULT_TENANT_CODE: str = "default"
    DEFAULT_TENANT_NAME: str = "默认租户"
    LOCAL_DEMO_ADMIN: bool = False
    FIRST_SUPERUSER: str = "admin@example.com"
    FIRST_SUPERUSER_PASSWORD: str = "change-me-in-env"
    # 历史演示管理员登录名：只在旧库还留有该邮箱的管理员时才配，默认不启用
    LEGACY_DEMO_LOGIN: str = ""

    # 原始语料根：必须在自己的 .env 里配成真实路径，默认值只是一个占位目录
    CORPUS_ROOT: str = "corpus"
    # 项目产物数据根：相对路径按仓库根解析，默认 data/（见 app/prototype/paths.py）
    DATA_ROOT: str = "data"
    MAX_PAGE_SIZE: int = 200

    # 原型生成器：相对路径按 apps/api 解析（见 app/prototype/paths.py）
    PROTOTYPE_ASSETS_DIR: str = "prototype_assets"
    PROTOTYPE_AGENT_CODE_DIR: str = "../agents"
    PROTOTYPE_NODE_BIN: str = "node"
    PROTOTYPE_PREVIEW_COOKIE_MINUTES: int = 30

    # 全局 AI 配置：pi agent 与后续原子侧 Agent 共用同一份；默认 <数据根>/ai
    AI_CONFIG_DIR: str = ""

    @model_validator(mode="after")
    def reject_insecure_production_defaults(self) -> "Settings":
        if self.ENVIRONMENT != "production":
            return self
        if self.DATABASE_URL.startswith("sqlite"):
            raise ValueError("Production must use PostgreSQL")
        if self.SECRET_KEY == "change-me-in-env":
            raise ValueError("SECRET_KEY must be set to a secure non-default value")
        if self.FIRST_SUPERUSER_PASSWORD == "change-me-in-env":
            raise ValueError("FIRST_SUPERUSER_PASSWORD must be set to a secure non-default value")
        if self.AUTH_MODE != "jwt":
            raise ValueError("Production must use AUTH_MODE=jwt")
        if self.AUTO_CREATE_TABLES:
            raise ValueError("Production must use Alembic; set AUTO_CREATE_TABLES=false")
        return self


settings = Settings()
