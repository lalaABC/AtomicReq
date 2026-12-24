"""共享词表:动作、终端、角色、过滤正则与文本清理。"""

from __future__ import annotations

import re

from app.extract.classify_patterns import normalize_text

ACTIONS: list[tuple[str, re.Pattern[str]]] = [
    ("登录", re.compile(r"登录|登陆")),
    ("注册", re.compile(r"注册|开户")),
    ("注销", re.compile(r"注销|销户")),
    ("支付", re.compile(r"支付|付款|缴费")),
    ("退款", re.compile(r"退款|退费|退货退款|退单")),
    ("下单", re.compile(r"下单|提交订单|创建订单")),
    ("购买", re.compile(r"购买|采购|下单购买")),
    ("充值", re.compile(r"充值|续费")),
    ("提现", re.compile(r"提现")),
    ("结算", re.compile(r"结算|对账|分账")),
    ("开票", re.compile(r"开票|发票")),
    ("审批", re.compile(r"审批|审核|复核|会签")),
    ("查询", re.compile(r"查询|检索|搜索|查找|筛选")),
    ("查看", re.compile(r"查看|展示|显示|浏览|阅读|呈现|查看详情")),
    ("申请", re.compile(r"申请|发起|提交申请")),
    ("加入", re.compile(r"加入|放入|添加至")),
    ("新增", re.compile(r"新增|添加|创建|新建|录入")),
    ("修改", re.compile(r"修改|编辑|更新|维护")),
    ("重置", re.compile(r"重置|还原|恢复|初始化")),
    ("删除", re.compile(r"删除|移除|清理|作废")),
    ("记录", re.compile(r"记录|留痕|登记")),
    ("标记", re.compile(r"标记|标注")),
    ("排序", re.compile(r"排序|排列")),
    ("导入", re.compile(r"导入")),
    ("导出", re.compile(r"导出|下载")),
    ("上传", re.compile(r"上传")),
    ("下载", re.compile(r"下载")),
    ("绑定", re.compile(r"绑定|解绑|关联")),
    ("授权", re.compile(r"授权|鉴权")),
    ("通知", re.compile(r"通知|推送|提醒|消息")),
    ("分享", re.compile(r"分享")),
    ("收藏", re.compile(r"收藏")),
    ("评价", re.compile(r"评价|评论|追评")),
    ("预约", re.compile(r"预约|预订|挂号")),
    ("核销", re.compile(r"核销|验证|验券")),
    ("发货", re.compile(r"发货|出库")),
    ("收货", re.compile(r"收货|签收|入库")),
    ("配送", re.compile(r"配送|派送|派工|调度")),
    ("计算", re.compile(r"计算|统计|汇总|核算")),
    ("配置", re.compile(r"配置|设置|参数")),
    ("管理", re.compile(r"管理|维护")),
    ("访问", re.compile(r"访问|进入|跳转|打开|点击|返回")),
    ("选择", re.compile(r"选择|选取|勾选")),
    ("填写", re.compile(r"填写|录入|输入")),
    ("提交", re.compile(r"提交|保存|确认")),
    ("取消", re.compile(r"取消|撤销|撤回")),
    ("分配", re.compile(r"分配|指派|分派")),
    ("同步", re.compile(r"同步|对接|集成")),
]

_TERMINALS: list[tuple[str, re.Pattern[str]]] = [
    ("小程序", re.compile(r"小程序|微信商城|公众号商城")),
    ("APP", re.compile(r"\bAPP\b|app|安卓|android|ios|手机端|移动端|员工手机端", re.I)),
    ("H5", re.compile(r"\bH5\b|公众号|移动网页", re.I)),
    ("PDA", re.compile(r"\bPDA\b|pda|手持机|采集器", re.I)),
    ("大屏", re.compile(r"大屏|数据看板|可视化大屏")),
    ("服务端", re.compile(r"服务端|接口服务|后端服务")),
    ("PC网站", re.compile(r"PC网站|PC官网|官网|门户网站|客户端（PC")),
    ("商家端", re.compile(r"商家端|商户端|供应商端|门店端")),
    (
        "PC后台",
        re.compile(r"PC后台|PC端|pc端|管理后台|后台|管理端|平台端|总后台|超级管理"),
    ),
]

_ROLES: list[tuple[str, re.Pattern[str]]] = [
    ("用户", re.compile(r"用户|买家|会员|患者|学员|顾客|客户|游客|\bC端\b|c端")),
    ("管理员", re.compile(r"管理员|平台|运营|审核员|审计员|财务|店长|老板|超级管理")),
    ("商家", re.compile(r"商家|店铺|门店|供应商|商户|代理商|合伙人|经纪人")),
    ("员工", re.compile(r"员工|师傅|教师|医生|护士|店员|司机|骑手|业务员|销售|审批人|发起人")),
    ("企业", re.compile(r"企业|公司")),
]

_NON_REQUIREMENT_SECTIONS = re.compile(
    r"项目背景|合作流程|报价|服务项|公司信息|团队|实施|运维|售后|培训|"
    r"文档说明|方案|架构|目录|术语|交付保障|实施建议|商业模式|运营模式|"
    r"开发模式|运营地点|平台端口|优先级|说明|备注"
)
_NON_REQUIREMENT_TEXT = re.compile(
    r"报价|工时|合计|人天|合同|付款方式|发票|税点|成本|预算|"
    r"项目背景|方案|架构|部署|运维|培训|售后|合作流程|公司|团队|案例|资质|"
    r"宗旨|核心价值|痛点|亮点|闭环|赋能|打造|致力于|商业模式|运营模式|"
    r"开发模式|运营地点|平台端口|优先级|交付保障|实施建议"
)
_QUOTE_ONLY = re.compile(r"^\s*(?:报价|价格|工时|费用|合计|备注|说明|注意|提示)\s*[:：]")
_PROSE_MARKERS = re.compile(
    r"本章|本文档|本节|如下|如上|以下|综上所述|总体来说|主要|核心|价值|目标|"
    r"背景|概述|原则|思路|方案|架构|部署|运维|售后|培训|实施|交付|"
    r"旨在|致力于|打造|赋能|闭环|痛点|亮点|优势|竞争力"
)
_VAGUE_MARKERS = re.compile(
    r"方便|快速|简洁|美观|友好|流畅|高效|合理|灵活|完善|优化|提升|加强|"
    r"支持多种|等等|其他|若干|必要时|尽量|尽可能|相关|等方面|用于$|等$"
)
_CONDITION_ONLY = re.compile(
    r"^(?:不可|不能|不得|禁止|仅|只能|需要|必须|如果|当|若|超过|至少|最多|"
    r"不超过|不低于|不高于|自动|默认)"
)
_BARE_FIELD = re.compile(
    r"^(?:查看|显示|展示)?(?:年龄|姓名|电话|手机号|地址|状态|时间|金额|数量|"
    r"单价|备注|编号|名称|类型|图片|附件|内容|标题|排序|标签|余额|积分)$"
)
_BAD_MODULE_LAST = re.compile(
    r"^(?:字段|枚举|日期|是否|金额|数量|状态|类型|名称|备注|说明|排序|标签|模块定位)$"
)
_FIELD_TAIL = re.compile(r"(?:字段|枚举|完整字段|规则说明|说明|规则)$")
_STATE_ONLY = re.compile(r"^(?:已|待|未|是|否|有|无)")
_LOCATOR_LIKE = re.compile(
    r"^(?:块\s*\d+|第\s*\d+\s*(?:页|行|段)(?:\s*/\s*块\s*\d+)?|段落\s*\d+|"
    r"sheet\s*\d+|工作表\s*\d*)$",
    re.I,
)
_FORMULA_ONLY = re.compile(r"[×*=]|(?:金额|费率|单价)\s*[+\-×*/]")
_GENERIC_OBJECT = re.compile(
    r"^(?:查看|查询|展示|显示|新增|修改|删除|编辑)"
    r"(?:列表记录|列表|记录|信息|数据|内容|详情)$"
)
_FIELD_LIST_MARK = re.compile(
    r"名称|编号|时间|状态|类型|金额|数量|单价|备注|描述|地址|电话|手机号|"
    r"身份证|联系人|图片|附件|内容|标题|排序|字段|枚举|标签"
)
_FIELD_SEPARATORS = re.compile(r"、|,|，|/|｜|\|")

_ACTION_PREFIX = re.compile(r"^(?:功能按钮|订单操作按钮|操作按钮|按钮)$")

_SUPPORT = re.compile(r"^(?:支持|可以|可|能够|实现|提供|允许|需要|需|进行)\s*")
_NUMBERING = re.compile(r"^(?:[（(]?[一二三四五六七八九十\d]+[)）、.．]\s*)")

_STOPWORDS = {
    "的",
    "了",
    "和",
    "与",
    "及",
    "或",
    "等",
    "可",
    "可以",
    "支持",
    "实现",
    "进行",
    "相关",
    "对应",
    "信息",
    "数据",
    "功能",
    "操作",
    "管理",
    "系统",
    "平台",
    "用户",
    "管理员",
    "员工",
    "商家",
}

_ESTIMATE_MODIFIERS: dict[str, dict[str, int]] = {
    "审批": {"backend": 1, "test": 1},
    "同步": {"backend": 1, "test": 1},
    "计算": {"backend": 1, "test": 1},
    "结算": {"backend": 1, "test": 1},
    "支付": {"backend": 1, "test": 1},
    "退款": {"backend": 1, "test": 1},
    "导出": {"backend": 1},
    "导入": {"backend": 1},
    "配置": {"backend": 1},
    "权限": {"backend": 1, "test": 1},
    "报表": {"backend": 1},
    "统计": {"backend": 1},
}

_ACCEPTANCE: dict[str, str] = {
    "登录": "登录成功后进入目标页面；失败时提示账号、密码或验证码错误",
    "注册": "注册成功后账号可用并可登录；重复账号或校验失败时给出明确提示",
    "注销": "注销成功后账号不可登录，关联数据处理符合规则",
    "支付": "支付成功后订单/账单状态更新；失败或取消时保留可重试入口",
    "退款": "退款申请提交成功并生成退款记录；审核/到账状态可查询",
    "下单": "订单提交成功后生成订单号并可查询；库存或校验失败时提示原因",
    "购买": "购买成功后生成订单/记录，支付或库存异常时有明确提示",
    "充值": "充值成功后余额/次数更新并可查询流水",
    "提现": "提现申请提交成功并生成记录；到账状态可查询",
    "结算": "结算结果生成且金额可核对；异常数据有提示或阻断",
    "开票": "开票申请提交成功并可查询开票状态",
    "审批": "审批通过/驳回后状态更新，发起人可查看结果",
    "查询": "符合条件的数据正确返回；无数据时有空状态提示",
    "查看": "页面/列表/详情正确展示；无数据或异常时有提示",
    "新增": "保存成功后记录可查询；必填/重复校验失败时提示原因",
    "修改": "保存成功后展示最新值；校验失败时保留原值并提示",
    "删除": "删除后列表不再展示；存在关联数据时按规则阻断或提示",
    "导入": "导入完成后显示成功/失败条数；失败数据可下载或查看原因",
    "导出": "导出文件生成成功且内容与筛选结果一致",
    "上传": "上传成功后文件可预览/下载；格式或大小不符时提示",
    "下载": "文件下载成功且内容完整",
    "绑定": "绑定/解绑成功后状态更新；校验失败时提示原因",
    "授权": "授权成功后获得对应能力；拒绝或失败时给出提示",
    "通知": "通知/推送成功发送，接收人可查看；失败时可重试或记录",
    "分享": "分享成功后生成可访问的分享内容",
    "收藏": "收藏/取消收藏后状态即时更新",
    "评价": "评价提交成功后展示；违规内容按规则处理",
    "预约": "预约成功后生成预约记录；时段/名额不足时提示",
    "核销": "核销成功后状态更新且不可重复核销",
    "发货": "发货后订单状态更新并可查询物流",
    "收货": "确认收货后订单状态更新并进入下一环节",
    "配送": "配送任务生成并分配给对应人员，状态可追踪",
    "计算": "计算结果准确，边界值和异常输入有处理",
    "配置": "配置保存后生效；非法配置被阻断并提示",
    "管理": "管理操作成功后数据即时更新；无权限时被阻断",
    "访问": "目标页面/功能可正常打开；无权限或不存在时有提示",
    "选择": "选择结果正确回填并可继续后续操作",
    "填写": "必填项校验通过后可保存；格式错误时提示",
    "提交": "提交成功后生成记录/进入下一状态；重复提交有防护",
    "取消": "取消成功后状态更新；不可取消场景有提示",
    "分配": "分配结果生效且相关人员可查看",
    "同步": "同步任务执行成功，数据一致；失败时可重试并记录",
}


def clean_text(text: str) -> str:
    text = normalize_text(str(text or ""))
    text = text.replace("｜", "|").replace("\u00a0", " ")
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ，,；;。:：")
    text = _NUMBERING.sub("", text)
    return text.strip()


def action_of(text: str) -> str:
    for label, pattern in ACTIONS:
        if pattern.search(text):
            return label
    return ""


def terminal_of(text: str) -> str:
    for label, pattern in _TERMINALS:
        if pattern.search(text):
            return label
    return ""


def role_of(text: str) -> str:
    for label, pattern in _ROLES:
        if pattern.search(text):
            return label
    return ""


def _has_action(text: str) -> bool:
    return bool(action_of(text))


def _is_short_label(text: str) -> bool:
    return len(text) <= 8 and not _has_action(text)


def _is_field_list(text: str) -> bool:
    if len(text) > 140:
        return False
    parts = [part for part in _FIELD_SEPARATORS.split(text) if part.strip()]
    if len(parts) < 3:
        return False
    if _has_action(text):
        return False
    return sum(1 for part in parts if _FIELD_LIST_MARK.search(part)) >= 2


def _is_long_prose(text: str) -> bool:
    return len(text) > 160 and text.count("，") + text.count(",") >= 3


def _strip_support(text: str) -> str:
    return _SUPPORT.sub("", text).strip()


def _clean_label(text: str) -> str:
    text = re.sub(r"^(?:功能|模块|页面|菜单)\s*[:：]?", "", text)
    text = re.sub(r"(?:功能|模块)$", "", text)
    return text.strip(" ，,；;。:：")
