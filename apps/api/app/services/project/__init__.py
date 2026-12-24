"""项目服务包：按职责拆分自原 `project_service` 模块。

- `access`: 可见性过滤、权限校验与评审锁版检查
- `lifecycle`: 项目 CRUD、列表摘要与从行业方案实例化
- `detail`: 项目详情读模型与原型/文档统计
- `members`: 项目成员管理
- `estimate`: 变体槽位校验与五岗位工时计算
- `requirements`: 项目需求项 CRUD、依赖推导与附加
"""

from __future__ import annotations

from .access import (
    DEPARTMENT_SCOPED_ROLES,
    _audit_creator_matches,
    _can_access_project,
    _creator_match,
    _member_exists,
    _visible_conditions,
    ensure_editable,
    latest_review,
    lock_project,
    require_project,
    require_project_access,
    touch_project,
    visible_project_ids_statement,
)
from .attributes import validate_project_links
from .detail import _customer_name, _owner_name, get_project
from .estimate import (
    _apply_estimate_delta,
    _apply_variant_delta,
    _option_delta_map,
    _validate_greenfield_estimate,
    compute_estimate,
    validate_variant_config,
)
from .greenfield import _next_greenfield_code
from .lifecycle import (
    _escape_like,
    _is_archive_toggle_only,
    _search_conditions,
    create_project,
    list_project_summaries,
    list_projects,
    update_project,
)
from .lifecycle_solution import create_project_from_solution
from .lifecycle_validation import _normalize_department, _validate_project_stage
from .members import (
    _serialize_member,
    add_project_member,
    list_project_members,
    remove_project_member,
)
from .requirements import (
    _create_requirement,
    add_requirement,
    add_requirement_bundle,
    list_requirements,
    remove_requirement,
    update_requirement,
)
from .requirements_dependencies import (
    _attach_dependencies,
    _dependency_recommended,
    _latest_version_for_atom,
    _project_atom_ids,
    dependency_suggestions,
    requirement_dependency_preview,
)
from .requirements_serialize import _requirement_dict

__all__ = [
    # access
    "DEPARTMENT_SCOPED_ROLES",
    "ensure_editable",
    "latest_review",
    "lock_project",
    "require_project",
    "require_project_access",
    "touch_project",
    "visible_project_ids_statement",
    # lifecycle
    "create_project",
    "create_project_from_solution",
    "get_project",
    "list_project_summaries",
    "list_projects",
    "update_project",
    # members
    "add_project_member",
    "list_project_members",
    "remove_project_member",
    # estimate
    "compute_estimate",
    "validate_variant_config",
    # requirements
    "add_requirement",
    "add_requirement_bundle",
    "dependency_suggestions",
    "list_requirements",
    "remove_requirement",
    "requirement_dependency_preview",
    "update_requirement",
    # 内部 helper（原模块可直接访问，门面保持兼容）
    "_audit_creator_matches",
    "_can_access_project",
    "_creator_match",
    "_member_exists",
    "_visible_conditions",
    "_apply_estimate_delta",
    "_apply_variant_delta",
    "_option_delta_map",
    "_validate_greenfield_estimate",
    "_customer_name",
    "_escape_like",
    "_is_archive_toggle_only",
    "_normalize_department",
    "_owner_name",
    "_search_conditions",
    "validate_project_links",
    "_validate_project_stage",
    "_serialize_member",
    "_attach_dependencies",
    "_create_requirement",
    "_dependency_recommended",
    "_latest_version_for_atom",
    "_next_greenfield_code",
    "_project_atom_ids",
    "_requirement_dict",
]
