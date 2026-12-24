"""原型生成器与项目产物的目录解析。

所有目录都来自 Settings（可被环境变量覆盖）：`PROTOTYPE_*` 一类相对 `apps/api`
解析，数据根 `DATA_ROOT` 相对仓库根解析，都不依赖进程 CWD——这样从仓库根、
apps/api 或测试里启动都指向同一处。

原型落盘目录只由「租户 + 项目 + 原型 id」推导，模型与前端都不传路径。

依赖方向：本模块只依赖 `app.core.config`，不依赖数据库/模型，保证
`python -m app.prototype.agent_bridge` 这类子进程也能安全导入。
"""

from __future__ import annotations

import re
from pathlib import Path

from app.core.config import settings

# apps/api
API_ROOT = Path(__file__).resolve().parents[2]
# 仓库根（AtomicReq/）
REPO_ROOT = API_ROOT.parents[1]


def resolve_api_dir(value: str, default: Path) -> Path:
    """相对 apps/api 解析的目录（原型与 AI 配置一类）；空值用 default。

    公开给迁移脚本等模块复用，保证各处相对路径解析规则唯一。
    """
    raw = str(value or "").strip()
    path = Path(raw).expanduser() if raw else default
    if not path.is_absolute():
        path = API_ROOT / path
    return path.resolve()


def resolve_repo_dir(value: str, default: Path) -> Path:
    """数据根一类的仓库级路径：相对值按仓库根解析；空值用 default。"""
    raw = str(value or "").strip()
    path = Path(raw).expanduser() if raw else default
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


# 浏览器侧资源：static/vendor、annotate.js、viewer 外壳
ASSETS_DIR = resolve_api_dir(settings.PROTOTYPE_ASSETS_DIR, API_ROOT / "prototype_assets")
STATIC_DIR = ASSETS_DIR / "static"
VIEWER_DIR = ASSETS_DIR / "viewer"
ADMIN_SHELL_DIR = VIEWER_DIR / "admin-shell"
MOBILE_SHELL_DIR = VIEWER_DIR / "mobile-shell"

# 项目产物数据根（导出包等）；可用 DATA_ROOT 环境变量指到临时目录。
DATA_ROOT = resolve_repo_dir(settings.DATA_ROOT, REPO_ROOT / "data")

# 全局 AI 配置：models.json / settings.json / mcp.json / .env / sessions
AI_CONFIG_DIR = resolve_api_dir(settings.AI_CONFIG_DIR, DATA_ROOT / "ai")
PI_AGENT_DIR = AI_CONFIG_DIR
ENV_PATH = AI_CONFIG_DIR / ".env"

# Node 智能体包（apps/agents）
AGENT_CODE_DIR = resolve_api_dir(settings.PROTOTYPE_AGENT_CODE_DIR, REPO_ROOT / "apps" / "agents")

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
STAGING_DIR_NAME = ".staging"


def _safe_id(kind: str, value: str) -> str:
    """目录名只允许数据库主键形态的 id，挡住用户输入里的斜杠与中文。"""
    if not _SAFE_ID.fullmatch(value or ""):
        raise ValueError(f"{kind} 不是安全的目录 id：{value!r}")
    return value


def data_root() -> Path:
    return DATA_ROOT


def tenant_dir(tenant_id: str) -> Path:
    return DATA_ROOT / "tenants" / _safe_id("租户 id", tenant_id)


def project_dir(tenant_id: str, project_id: str) -> Path:
    return tenant_dir(tenant_id) / "projects" / _safe_id("项目 id", project_id)


def exports_dir(tenant_id: str, project_id: str) -> Path:
    return project_dir(tenant_id, project_id) / "exports"


def prototypes_dir(tenant_id: str, project_id: str) -> Path:
    return project_dir(tenant_id, project_id) / "prototypes"


def prototype_dir(tenant_id: str, project_id: str, prototype_id: str) -> Path:
    return prototypes_dir(tenant_id, project_id) / _safe_id("原型 id", prototype_id)


def prototype_staging_dir(tenant_id: str, project_id: str, prototype_id: str, run_id: str) -> Path:
    """一次生成运行的暂存目录：正式目录先不动，校验通过再整体替换。"""
    return (
        prototype_dir(tenant_id, project_id, prototype_id)
        / STAGING_DIR_NAME
        / _safe_id("运行 id", run_id)
    )


def data_relative(path: Path | str) -> str:
    """把数据根下的绝对路径存成相对路径（POSIX 分隔符）。"""
    return Path(path).resolve().relative_to(DATA_ROOT).as_posix()


def resolve_data_path(relative: str) -> Path:
    """把库里的相对路径还原成绝对路径；越出数据根直接拒绝。"""
    target = (DATA_ROOT / relative).resolve()
    if not target.is_relative_to(DATA_ROOT):
        raise ValueError(f"路径越出数据根：{relative!r}")
    return target


def corpus_relative(path: Path | str, root: Path | str | None = None) -> str:
    """原始资料路径存成相对 CORPUS_ROOT 的形式；不在语料根下的原样保留。

    相对值按语料根解析（不依赖进程 CWD）；``..`` 跳出语料根的相对值不算有效，
    与语料根外的绝对路径一样返回解析后的绝对路径。
    """
    base = Path(root or settings.CORPUS_ROOT).expanduser().resolve()
    raw = Path(path).expanduser()
    resolved = (raw if raw.is_absolute() else base / raw).resolve()
    try:
        return resolved.relative_to(base).as_posix()
    except ValueError:
        return str(resolved)


def ensure_dirs() -> None:
    """启动时确保运行目录存在（不播种示例项目）。"""
    AI_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
