"""冷启动种子数据：企业协同标准功能清单。"""

from __future__ import annotations

from typing import Any

SEED_ATOMS_COLLABORATION: list[dict[str, Any]] = [
    # --- 企业内部审批与协同 ---
    {
        "code": "REQ-OA-FORM",
        "name": "可视化审批表单设计器",
        "domain": "企业协同",
        "module_path": "流程审批引擎/表单与流程",
        "statement": "支持管理员通过拖拽组件配置审批单字段、必填校验、显隐联动与明细子表。",
        "terminals": ["Web 工作台"],
        "roles": ["系统管理员", "流程管理员"],
        "estimate": {"product": 8, "design": 6, "frontend": 18, "backend": 14, "test": 8},
        "acceptance": [
            {
                "scenario": "发布自定义审批表单供员工发起",
                "given": "管理员在设计器中配置文本框、日期与附件控件",
                "when": "保存并发布表单版本",
                "then": "员工端申请入口可立即渲染该表单并提交",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-OA-FLOW",
        "name": "多级会签与条件分支路由",
        "domain": "企业协同",
        "module_path": "流程审批引擎/表单与流程",
        "statement": (
            "支持串行审批、多人会签/或签、条件网关路由、加签转交与退回重提等完整审批语义。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["审批人", "流程管理员"],
        "estimate": {"product": 8, "design": 4, "frontend": 14, "backend": 20, "test": 10},
        "acceptance": [
            {
                "scenario": "条件分支路由至对应审批节点",
                "given": "流程已配置请假天数大于 3 天需总监会签",
                "when": "员工提交 5 天请假单",
                "then": "部门主管同意后自动流转至总监会签节点",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-OA-SLA",
        "name": "审批超时催办与 SLA 升级",
        "domain": "企业协同",
        "module_path": "流程审批引擎/表单与流程",
        "statement": (
            "支持为每个审批节点设置处理时限，超时自动发送催办提醒并可按规则升级至上级主管。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["审批人", "流程管理员"],
        "estimate": {"product": 4, "design": 2, "frontend": 6, "backend": 10, "test": 4},
        "acceptance": [
            {
                "scenario": "节点超时自动催办并升级",
                "given": "审批节点 SLA 设为 24 小时",
                "when": "审批人 24 小时未处理",
                "then": "系统发送催办通知并在二次超时后抄送上级",
                "category": "boundary",
            }
        ],
    },
    {
        "code": "REQ-OA-TICKET",
        "name": "费用报销与采购申请单据中心",
        "domain": "企业协同",
        "module_path": "流程审批引擎/单据中心",
        "statement": (
            "内置报销、请假、采购、用印四类标准单据模板，支持单据草稿箱、附件上传与打印模板。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["普通员工", "部门主管"],
        "estimate": {"product": 6, "design": 4, "frontend": 12, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "发起标准采购申请并查看审批轨迹",
                "given": "员工已登录协同工作台",
                "when": "填写采购明细并提交审批",
                "then": "单据进入在途列表并实时展示审批进度时间线",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-OA-SEAL",
        "name": "电子签章与审批归档导出",
        "domain": "企业协同",
        "module_path": "流程审批引擎/单据中心",
        "statement": (
            "审批通过后自动生成带审批意见与防伪水印的 PDF 归档件，支持对接合规电子签章服务。"
        ),
        "terminals": ["Web 工作台"],
        "roles": ["法务", "档案管理员"],
        "estimate": {"product": 4, "design": 2, "frontend": 6, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "审批终审后生成防伪归档 PDF",
                "given": "审批单处于已批准状态",
                "when": "档案员点击归档导出",
                "then": "下载包含完整节点意见与时间戳水印的 PDF 文件",
                "category": "main",
            }
        ],
    },
    # --- 组织架构与协同门户 ---
    {
        "code": "REQ-OA-ORG",
        "name": "组织架构与多角色 RBAC 权限",
        "domain": "企业协同",
        "module_path": "组织与协同门户/组织与权限",
        "statement": (
            "维护多级部门树、岗位与汇报关系，提供菜单权限、按钮权限及本部门/全公司数据范围隔离。"
        ),
        "terminals": ["Web 工作台"],
        "roles": ["系统管理员", "HR"],
        "estimate": {"product": 6, "design": 4, "frontend": 10, "backend": 14, "test": 6},
        "acceptance": [
            {
                "scenario": "按角色与部门隔离数据访问",
                "given": "普通员工仅具备本部门数据权限",
                "when": "尝试查询其他部门审批单",
                "then": "接口仅返回本人及本部门授权范围内记录",
                "category": "permission",
            }
        ],
    },
    {
        "code": "REQ-OA-SSO",
        "name": "企微与钉钉单点登录同步",
        "domain": "企业协同",
        "module_path": "组织与协同门户/组织与权限",
        "statement": (
            "支持通过 OIDC/OAuth2 对接企业微信与钉钉免登，并定时增量同步组织部门与在职人员。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["系统管理员", "普通员工"],
        "estimate": {"product": 4, "design": 2, "frontend": 6, "backend": 12, "test": 6},
        "acceptance": [
            {
                "scenario": "企业微信工作台一键免登",
                "given": "已完成企微应用凭证配置与人员同步",
                "when": "员工从企微工作台点击应用图标",
                "then": "自动完成身份校验并进入个人待办首页",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-OA-TODO",
        "name": "统一待办与已办工作台",
        "domain": "企业协同",
        "module_path": "组织与协同门户/消息与待办",
        "statement": (
            "汇聚所有在途待审批、待阅读与已办结事项，支持按紧急程度筛选及移动端快捷批量审批。"
        ),
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["普通员工", "审批人"],
        "estimate": {"product": 4, "design": 6, "frontend": 10, "backend": 10, "test": 4},
        "acceptance": [
            {
                "scenario": "审批人批量处理待办事项",
                "given": "审批人待办箱中有 3 条同类待审单据",
                "when": "勾选并点击批量同意",
                "then": "3 条单据状态同步更新并从待办列表移除",
                "category": "main",
            }
        ],
    },
    {
        "code": "REQ-OA-NOTIFY",
        "name": "多渠道消息通知中心",
        "domain": "企业协同",
        "module_path": "组织与协同门户/消息与待办",
        "statement": "统一管理站内信、邮件与企微/钉钉消息模板，支持消息已读回执与失败重试队列。",
        "terminals": ["Web 工作台", "移动端 H5"],
        "roles": ["普通员工", "系统管理员"],
        "estimate": {"product": 4, "design": 2, "frontend": 6, "backend": 10, "test": 4},
        "acceptance": [
            {
                "scenario": "审批到达多渠道触达通知",
                "given": "已开启站内信与企微通知渠道",
                "when": "单据流转至新审批人",
                "then": "审批人同时收到站内未读提醒与企微卡片消息",
                "category": "main",
            }
        ],
    },
]
