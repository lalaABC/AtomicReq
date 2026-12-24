"""向后兼容门面：项目服务已拆分到 `app.services.project` 包。

拆分明细：
- `project.access`: 可见性过滤、权限校验与评审锁版检查
- `project.lifecycle`: 项目 CRUD、列表摘要与从行业方案实例化
- `project.members`: 项目成员管理
- `project.estimate`: 变体槽位校验与五岗位工时计算
- `project.requirements`: 项目需求项 CRUD、依赖推导与附加

保留本模块是为了让既有的 `from app.services import project_service` 与
`from app.services.project_service import ...` 调用一行不改；新代码可直接
从 `app.services.project` 导入。
"""

from __future__ import annotations

from app.services.project import *  # noqa: F401,F403
from app.services.project import __all__ as _project_all

__all__ = list(_project_all)
