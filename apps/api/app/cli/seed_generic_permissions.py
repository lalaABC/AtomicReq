# ruff: noqa: E501
"""通用种子库：权限与审计类原子。"""

from __future__ import annotations

PERMISSION_ATOMS: list[dict] = [
    # ---------------- 权限与审计 ----------------
    {
        "code": "REQ-GEN-IAM-ORG",
        "name": "组织架构维护",
        "aliases": ["部门管理", "组织树", "机构管理"],
        "module": "通用/权限/组织",
        "statement": "管理员可维护多级组织/部门树，并为部门设置负责人和排序。",
        "terminals": ["PC后台"],
        "roles": ["管理员"],
        "rules": ["部门名称同级唯一", "删除部门前必须没有子部门和在职员工", "组织树最多5级"],
        "exclusions": ["不包含员工账号管理"],
        "estimate": {"product": 2, "design": 1, "frontend": 5, "backend": 5, "test": 3},
        "acceptance": [
            ("新增子部门", "父部门存在", "填写部门名称并保存", "子部门出现在组织树中", "main"),
            (
                "删除有子部门的节点被拒绝",
                "部门下存在子部门",
                "点击删除",
                "提示先处理子部门",
                "exception",
            ),
        ],
    },
    {
        "code": "REQ-GEN-IAM-EMPLOYEE",
        "name": "员工账号管理",
        "aliases": ["用户管理", "员工管理", "账号管理"],
        "module": "通用/权限/组织",
        "statement": "管理员可新增、编辑、停用员工账号，并分配所属部门与角色。",
        "terminals": ["PC后台"],
        "roles": ["管理员"],
        "rules": ["手机号或工号唯一", "停用账号立即失去登录权限", "员工离职只停用不删除"],
        "exclusions": ["不包含角色权限定义"],
        "estimate": {"product": 2, "design": 1, "frontend": 5, "backend": 5, "test": 3},
        "acceptance": [
            (
                "新增员工并分配角色",
                "部门与角色已存在",
                "填写员工信息并保存",
                "员工可登录且拥有对应角色",
                "main",
            ),
            ("停用员工账号", "员工账号正常", "点击停用", "账号无法登录且历史数据保留", "main"),
        ],
    },
    {
        "code": "REQ-GEN-IAM-DATA-SCOPE",
        "name": "数据范围权限",
        "aliases": ["数据权限", "行权限", "组织数据隔离"],
        "module": "通用/权限/数据",
        "statement": "按角色配置数据可见范围，支持本人、本部门、本部门及下级、全部四种范围。",
        "terminals": ["PC后台"],
        "roles": ["管理员"],
        "rules": [
            "数据范围按组织树实时计算",
            "一个用户多角色时取最大范围",
            "超出范围的数据不可见也不可导出",
        ],
        "exclusions": ["不包含字段级权限"],
        "estimate": {"product": 3, "design": 1, "frontend": 4, "backend": 10, "test": 5},
        "acceptance": [
            (
                "部门负责人只能看本部门数据",
                "角色数据范围为本人及本部门",
                "查询订单列表",
                "仅返回本部门订单",
                "main",
            ),
            (
                "越权导出被拒绝",
                "用户无全量范围",
                "尝试导出全量数据",
                "提示无权限并拒绝",
                "permission",
            ),
        ],
    },
    {
        "code": "REQ-GEN-AUDIT-OPLOG",
        "name": "操作日志查询",
        "aliases": ["审计日志", "操作记录", "日志管理"],
        "module": "通用/审计/日志",
        "statement": "系统记录关键业务操作的操作人、时间、对象、动作和前后变化，管理员可按条件查询。",
        "terminals": ["PC后台"],
        "roles": ["管理员", "审计员"],
        "rules": ["日志不可修改和删除", "默认保留3年", "敏感字段在日志中脱敏"],
        "exclusions": ["不包含应用运行日志"],
        "estimate": {"product": 2, "design": 1, "frontend": 4, "backend": 6, "test": 3},
        "acceptance": [
            ("查询某用户操作记录", "日志已产生", "按操作人筛选", "返回该用户的操作列表", "main"),
            ("删除日志被拒绝", "日志已存在", "调用删除接口", "提示日志不可删除", "permission"),
        ],
    },
    {
        "code": "REQ-GEN-AUDIT-LOGINLOG",
        "name": "登录日志查询",
        "aliases": ["登录记录", "会话管理", "异地登录"],
        "module": "通用/审计/日志",
        "statement": "系统记录每次登录的时间、IP、设备和结果，管理员可查询并强制下线会话。",
        "terminals": ["PC后台"],
        "roles": ["管理员", "用户"],
        "rules": ["记录成功与失败登录", "支持按用户和时间筛选", "强制下线后令牌立即失效"],
        "exclusions": ["不包含操作日志"],
        "estimate": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 2},
        "acceptance": [
            ("查询登录记录", "用户有登录历史", "按用户筛选", "返回时间、IP、设备与结果", "main"),
            ("强制下线", "用户当前在线", "管理员点击强制下线", "该用户令牌立即失效", "main"),
        ],
    },
]
