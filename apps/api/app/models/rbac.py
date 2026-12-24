from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow

DATA_SCOPE_OWN = "own"
DATA_SCOPE_DEPARTMENT = "department"
DATA_SCOPE_ALL = "all"

DATA_SCOPE_ORDER: dict[str, int] = {
    DATA_SCOPE_OWN: 1,
    DATA_SCOPE_DEPARTMENT: 2,
    DATA_SCOPE_ALL: 3,
}
VALID_DATA_SCOPES: tuple[str, ...] = (
    DATA_SCOPE_OWN,
    DATA_SCOPE_DEPARTMENT,
    DATA_SCOPE_ALL,
)

# 6 大业务域 × 23 个原子权限点
RBAC_PERMISSION_DOMAINS: tuple[dict[str, object], ...] = (
    {
        "domain": "project",
        "label": "项目与工作空间",
        "permissions": [
            {
                "code": "project.view",
                "name": "查看项目",
                "description": "查看可见范围内的售前项目与详情",
            },
            {"code": "project.create", "name": "创建项目", "description": "新建售前项目工作空间"},
            {"code": "project.edit", "name": "编辑项目", "description": "修改项目基础信息与阶段"},
            {
                "code": "project.delete",
                "name": "归档/删除项目",
                "description": "归档或清理售前项目",
            },
        ],
    },
    {
        "domain": "agent",
        "label": "AI 需求沟通与装配",
        "permissions": [
            {
                "code": "agent.chat",
                "name": "智能体对话",
                "description": "在沟通台向需求装配智能体发送需求与追问",
            },
            {
                "code": "agent.adopt",
                "name": "采纳装配方案",
                "description": "确认、微调并同步智能体生成的候选方案",
            },
        ],
    },
    {
        "domain": "workspace",
        "label": "方案清单与客户原型",
        "permissions": [
            {
                "code": "scope.edit",
                "name": "编辑方案清单",
                "description": "维护项目需求条目与规则/流程配置（不含工时）",
            },
            {
                "code": "estimate.edit",
                "name": "维护需求工时",
                "description": "手工新增或修改需求的五岗位预估工时；AI 生成与组长核定不受此限",
            },
            {
                "code": "scope.export",
                "name": "导出交付文档",
                "description": "导出需求方案文档、清单与工时表",
            },
            {
                "code": "prototype.generate",
                "name": "生成客户原型",
                "description": "触发原型生成智能体绘制与批注重绘",
            },
            {
                "code": "prototype.lock",
                "name": "人工精修锁",
                "description": "锁定或解锁人工精修的客户原型页面",
            },
        ],
    },
    {
        "domain": "review",
        "label": "定稿锁版与工时评审",
        "permissions": [
            {
                "code": "review.submit",
                "name": "提交定稿送审",
                "description": "清零必答问题后发起定稿锁版送审及开启修订",
            },
            {
                "code": "review.approve",
                "name": "核定工时与审批",
                "description": "调整核定工时、批准锁版或驳回重改",
            },
        ],
    },
    {
        "domain": "asset",
        "label": "标准资产库与成长待审",
        "permissions": [
            {
                "code": "asset.view",
                "name": "查看标准资产",
                "description": "浏览行业方案、模块、标准功能、规则与流程",
            },
            {
                "code": "asset.edit",
                "name": "维护标准资产",
                "description": "创建和编辑标准功能、变体、规则与流程",
            },
            {
                "code": "asset.publish",
                "name": "发布标准版本",
                "description": "发布标准功能与模板的不可变版本",
            },
            {
                "code": "asset.delete",
                "name": "归档/删除资产",
                "description": "归档或停用公司标准资产",
            },
            {
                "code": "promotion.review",
                "name": "查看入库待审",
                "description": "查看和微调项目反哺抽取的入库候选",
            },
            {
                "code": "promotion.approve",
                "name": "批准入库待审",
                "description": "批准或驳回资产入库待审写入正式库",
            },
        ],
    },
    {
        "domain": "system",
        "label": "系统治理与安全审计",
        "permissions": [
            {
                "code": "rbac.manage",
                "name": "角色与权限管理",
                "description": "管理成员账号、自定义角色与多角色分配",
            },
            {
                "code": "ai_hub.manage",
                "name": "智能体中心管理",
                "description": "配置三大专职智能体、模型凭据与配额",
            },
            {
                "code": "audit.view",
                "name": "查看审计日志",
                "description": "检索和查看操作与调工时审计记录",
            },
            {
                "code": "system.settings",
                "name": "系统基础设置",
                "description": "维护租户级系统参数与全局配置",
            },
        ],
    },
)

ALL_PERMISSIONS: tuple[str, ...] = tuple(
    perm["code"]
    for group in RBAC_PERMISSION_DOMAINS
    for perm in group["permissions"]  # type: ignore[index]
)
ALL_PERMISSIONS_SET: frozenset[str] = frozenset(ALL_PERMISSIONS)

SYSTEM_ROLE_TEMPLATES: tuple[dict[str, object], ...] = (
    {
        "code": "bd",
        "name": "商务 / 售前",
        "description": "粘贴客户原话 AI 起盘、维护本人创建或参与的项目方案、发起定稿送审",
        "is_system": True,
        "data_scope": DATA_SCOPE_OWN,
        "permissions": [
            "project.view",
            "project.create",
            "project.edit",
            "agent.chat",
            "agent.adopt",
            "scope.edit",
            "scope.export",
            "prototype.generate",
            "review.submit",
        ],
    },
    {
        "code": "pm",
        "name": "产品经理",
        "description": "全权维护公司标准资产库、审核入库待审、维护本部门项目方案与原型",
        "is_system": True,
        "data_scope": DATA_SCOPE_DEPARTMENT,
        "permissions": [
            "project.view",
            "project.create",
            "project.edit",
            "agent.chat",
            "agent.adopt",
            "scope.edit",
            "scope.export",
            "prototype.generate",
            "prototype.lock",
            "review.submit",
            "asset.view",
            "asset.edit",
            "asset.publish",
            "asset.delete",
            "promotion.review",
            "promotion.approve",
        ],
    },
    {
        "code": "reviewer",
        "name": "商务组长 / 评审负责人",
        "description": "在本部门项目定稿锁版阶段核定工时、查看留痕、批准解锁合同附件或驳回重改",
        "is_system": True,
        "data_scope": DATA_SCOPE_DEPARTMENT,
        "permissions": [
            "project.view",
            "scope.export",
            "review.approve",
            "estimate.edit",
            "audit.view",
        ],
    },
    {
        "code": "admin",
        "name": "系统管理员",
        "description": "全公司项目与系统治理权限（内置防锁死保护）",
        "is_system": True,
        "data_scope": DATA_SCOPE_ALL,
        "permissions": list(ALL_PERMISSIONS),
    },
)

SYSTEM_ROLE_TEMPLATE_MAP: dict[str, dict[str, object]] = {
    str(tpl["code"]): tpl for tpl in SYSTEM_ROLE_TEMPLATES
}

# Legacy role fallback (e.g. historical `qa` accounts) when not bound to an RbacRole row.
LEGACY_ROLE_FALLBACKS: dict[str, dict[str, object]] = {
    "qa": {
        "data_scope": DATA_SCOPE_DEPARTMENT,
        "permissions": ["project.view", "scope.export"],
    },
}


def max_data_scope(scopes: list[str] | tuple[str, ...] | set[str]) -> str:
    best = DATA_SCOPE_OWN
    best_rank = DATA_SCOPE_ORDER[best]
    for scope in scopes:
        rank = DATA_SCOPE_ORDER.get(scope, 0)
        if rank > best_rank:
            best = scope
            best_rank = rank
    return best


class RbacRole(TenantScoped, table=True):
    """Tenant-scoped RBAC role (4 built-in system templates + custom roles)."""

    __tablename__: Any = "rbac_role"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_rbac_role_tenant_code"),
        Index("ix_rbac_role_tenant_system", "tenant_id", "is_system"),
        CheckConstraint(
            "data_scope IN ('own','department','all')",
            name="ck_rbac_role_data_scope",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("rol"), primary_key=True)
    code: str = Field(index=True)
    name: str
    description: str | None = Field(default=None, sa_column=Column(Text))
    is_system: bool = Field(default=False, index=True)
    data_scope: str = Field(default=DATA_SCOPE_OWN, index=True)
    permissions: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class UserRoleBinding(TenantScoped, table=True):
    """Many-to-many binding between AppUser and RbacRole for multi-role union."""

    __tablename__: Any = "user_role_binding"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_role_binding_user_role"),
        Index("ix_user_role_binding_tenant_user", "tenant_id", "user_id"),
    )

    id: str = Field(default_factory=lambda: new_id("urb"), primary_key=True)
    user_id: str = Field(foreign_key="app_user.id", index=True)
    role_id: str = Field(foreign_key="rbac_role.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class Department(TenantScoped, table=True):
    """Tenant-scoped organizational department managed exclusively by admins."""

    __tablename__: Any = "department"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_department_tenant_name"),
        Index("ix_department_tenant_name", "tenant_id", "name"),
    )

    id: str = Field(default_factory=lambda: new_id("dep"), primary_key=True)
    name: str = Field(index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
