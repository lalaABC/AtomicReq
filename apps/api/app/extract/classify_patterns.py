from __future__ import annotations

import re
import unicodedata
from typing import Any

_STRUCTURAL_LABELS = {
    "前端",
    "后端",
    "后台",
    "管理后台",
    "管理端",
    "用户端",
    "商家端",
    "平台端",
    "门店端",
    "供应商",
    "小程序",
    "app",
    "h5",
    "pc",
    "pc后台",
    "功能清单",
    "功能列表",
    "功能模块",
    "需求说明",
    "需求清单",
    "备注",
    "说明",
    "目录",
    "其他",
    "模块",
    "页面",
    "菜单",
    "接口",
    "数据库",
    "项目流程",
    "报价",
    "工期",
    "付款方式",
    "售后",
    "维护",
    "培训",
    "文档",
    "设计",
    "ui设计",
    "ue设计",
    "原型设计",
    "测试",
    "上线",
    "运维",
    "部署",
    "验收",
}
_TERMINAL_PATTERNS = [
    ("小程序", re.compile(r"小程序|微信商城|公众号商城")),
    ("APP", re.compile(r"\bAPP\b|app|安卓|android|ios|移动端|手机端", re.I)),
    ("H5", re.compile(r"\bH5\b|公众号|网页|移动网页", re.I)),
    ("PC后台", re.compile(r"PC后台|pc端总后台|管理后台|后台|管理端|平台端|商家端|门店端|供应商")),
    ("服务端", re.compile(r"服务端|后端服务|接口服务")),
]
_ROLE_PATTERNS = [
    ("用户", re.compile(r"用户|买家|会员|患者|学员|顾客|客户|游客")),
    ("管理员", re.compile(r"管理员|平台|运营|审核员|审计员|财务")),
    ("商家", re.compile(r"商家|店铺|门店|供应商|商户")),
    ("员工", re.compile(r"员工|师傅|教师|医生|护士|店员|审批人|发起人|拟办人")),
]
_REQUIREMENT_VERBS = re.compile(
    r"支持|可以|可|能够|实现|提供|展示|查询|添加|删除|修改|编辑|上传|下载|支付|退款|"
    r"登录|注册|绑定|校验|审核|审批|推送|通知|生成|导出|导入|统计|设置|管理|查看|选择|"
    r"填写|提交|取消|确认|发送|接收|分配|计算|记录|同步|对接|限制|禁止|自动|允许|发起|"
    r"处理|接单|拒绝|评价|收藏|分享|评论|预约|核销|签到|开单|提现|充值|扣回|发放|匹配|"
    r"冻结|解冻|发货|收货|开票|注销|修改密码|重置|筛选|显示|录入|输入|判定|识别|扣减|"
    r"配置|提醒|分账|订阅|点击|跳转|进入|导航"
)
_EXCLUSION_MARKERS = re.compile(r"不支持|不包含|不含|除外|禁止|不需要|不做|不考虑|不可")
_NFR_MARKERS = re.compile(
    r"性能|并发|响应时间|P95|P99|安全|权限|日志|审计|可用性|兼容|加密|备份|容灾|稳定性"
)
_DATA_MARKERS = re.compile(r"导入|导出|报表|统计|批量|Excel|excel|数据字典|列表分页")
_ACCEPTANCE_MARKERS = re.compile(
    r"成功|失败|提示|跳转|生成|状态变为|可查看|可查询|可导出|显示|返回|拒绝"
)
_PROCESS_MARKERS = re.compile(
    r"流程|节点|步骤|流转|审批|会签|抄送|驳回|撤回|提交后|审核通过后|状态变为|"
    r"然后|之后|下一步|发起|处理人|审批人|待审核|待处理|待接单|到店核销"
)
_PROCESS_ARROW = re.compile(r"→|->|=>|—>|＞")
_RULE_STRONG = re.compile(
    r"必须|只能|不超过|至少|最多|不得|禁止|按.{0,16}(计算|发放|扣回|返还|收取)|按照|超过.{0,12}(需|要|必须|审批)|"
    r"满.{0,8}减|自动|默认|时限|小时内|天内|工作日内|比例|上限|下限|阈值|权限|"
    r"由.{0,12}(输入|填写|判定|计算|决定)|仅.{0,12}(扣减|参与|可|直推|间推|收益|可见)|不参与|判定|识别|首单|首次|"
    r"计算顺序|先.{0,4}算|后.{0,4}(加运费|加价|加收)|运费|折扣|"
    r"可见范围|仅.{0,8}可|需要.{0,8}审批|无需.{0,8}审批"
)
_CONDITIONAL = re.compile(r"如果|当|若|一旦|超过|小于|大于|不低于|不高于")
_QUOTE_MARKERS = re.compile(
    r"工时|人天|人日|报价|价格|费用|合计|付款|税费|金额|万元|\d+\s*万|\d+\s*元"
)
_QUOTE_STRONG = re.compile(r"工时|人天|人日|费用合计|合计|税费|万元|\d+\s*万|\d+\s*元")
_RATIO = re.compile(r"\d+\s*:\s*\d+")
_COMPANY_MARKERS = re.compile(
    r"公司地址|公司名称|联系电话|联系人|邮箱|营业执照|税号|开户行|地址[:：]|电话[:：]"
)
_SERVICE_MARKERS = re.compile(
    r"UI设计|UE设计|原型设计|界面设计|视觉设计|封闭开发|内部测试|外部测试|部署|培训|"
    r"运维|售后|维护|文档编写|需求梳理|项目实施|上线|测试"
)
_QUESTIONNAIRE_MARKERS = re.compile(r"问卷|调查|单选|多选|请选择|第[一二三四五六七八九十]+部分|□")
_TECH_MARKERS = re.compile(
    r"数据库|云函数|文件存储|静态托管|服务器|域名|SSL|CDN|对象存储|"
    r"QoS|MQTT|HTTP|API|USB|4G|DTU|HYPERLINK|https?://|BFF",
    re.I,
)
_DOMAIN_RULES = (
    ("settlement", re.compile(r"结算|分账|佣金|提现|充值|发票|对账|手续费")),
    ("payment", re.compile(r"支付|收银|付款|微信零钱")),
    ("fulfillment", re.compile(r"发货|物流|配送|快递|核销|履约|签收|退货|上门")),
    ("member", re.compile(r"会员|积分|等级|优惠券|折扣|权益")),
    ("booking", re.compile(r"预约|排班|签到|课时|课程|挂号")),
    ("education", re.compile(r"课程|课时|学员|教师|教务")),
    ("medical", re.compile(r"患者|医生|护士|病历|处方|挂号")),
    ("iam", re.compile(r"权限|角色|组织|部门|岗位|员工账号|审批人")),
    ("account", re.compile(r"账号|登录|注册|密码|手机号|实名|认证|授权")),
    ("content", re.compile(r"内容|文章|轮播|评论|收藏|分享|搜索|分类")),
    ("store", re.compile(r"门店|店铺|商家|供应商")),
    ("crm", re.compile(r"商机|线索|客户|公海|合同|销售")),
    ("enterprise", re.compile(r"审批|考勤|会议|通知|文件|表单|待办|日志|审计")),
    ("data", re.compile(r"报表|统计|导入|导出|数据字典|指标")),
    ("integration", re.compile(r"对接|接口|API|同步|第三方|SDK", re.I)),
    ("trade", re.compile(r"商品|订单|购物车|库存|价格|规格")),
)
_SECTION_MARKERS = re.compile(
    r"^(本章节|本文|如下|以下|介绍|说明[:：]|项目背景|方案|架构|合作流程|运维|实施)"
)
_FIELD_NOUNS = re.compile(
    r"字段|列表|菜单|状态|单号|备注|时间|名称|编号|ID|图标|图片|文字|地址|电话|数量|价格|金额"
)
_MUST = re.compile(r"必须|需要|需|要求|不得|禁止|应")
_SHOULD = re.compile(r"建议|应当|应该")
_MAY = re.compile(r"可以|可|支持|允许|能够")
_UNKNOWN = re.compile(r"待定|后续|再说|看情况|暂不|暂缓|可选")
_NUMBER_UNIT = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>个工作日|工作日|小时|分钟|天|日|元|万元|万|%|次|条|人|张|倍|积分|公里)"
)
_FULL_REDUCE = re.compile(
    r"满\s*(?P<threshold>\d+(?:\.\d+)?)\s*(?:元)?\s*减\s*"
    r"(?P<reduce>\d+(?:\.\d+)?)"
)


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u200e", "").replace("\u200f", "")
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    text = text.replace("\u3000", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text).strip()
    text = re.sub(r"^[\s\-•*·（）()【】\[\]0-9]+[.、)）]?\s*", "", text)
    return text.strip("；;。 ")


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"[。；;\n]", text)
    return [part.strip(" ，,；;。") for part in parts if part.strip(" ，,；;。")]


def _has_verb(text: str) -> bool:
    return bool(_REQUIREMENT_VERBS.search(text))


def _verb_count(text: str) -> int:
    return len(_REQUIREMENT_VERBS.findall(text))


def _is_structural(text: str) -> bool:
    lowered = text.lower().strip()
    if lowered in _STRUCTURAL_LABELS:
        return True
    if len(text) <= 10 and re.search(r"(模块|功能|列表|中心|详情|设置|配置|管理)$", text):
        return True
    if len(text) <= 8 and not _has_verb(text):
        return True
    if not _has_verb(text) and text.count("、") >= 2 and len(text) <= 60:
        return True
    return False


def _terminals(text: str) -> list[str]:
    found = []
    for label, pattern in _TERMINAL_PATTERNS:
        if pattern.search(text) and label not in found:
            found.append(label)
    return found


def _roles(text: str) -> list[str]:
    found = []
    for label, pattern in _ROLE_PATTERNS:
        if pattern.search(text) and label not in found:
            found.append(label)
    return found


def _is_tech_or_section(text: str) -> bool:
    return bool(_TECH_MARKERS.search(text) or _SECTION_MARKERS.search(text))


def _is_list_like(text: str) -> bool:
    separators = text.count("、") + text.count("/") + text.count(",")
    if separators < 2 or len(text) > 100:
        return False
    if re.match(
        r"^(支持|可以|可|实现|提供|允许|能够|查看|查询|显示|填写|提交|录入|输入|选择|配置|设置|管理|维护)",
        text,
    ):
        return False
    if _FIELD_NOUNS.search(text):
        return True
    return text.count("、") >= 3 and not re.search(r"[。；;]", text)


def _is_status_list(text: str) -> bool:
    if "状态" not in text:
        return False
    if text.count("/") >= 2:
        return True
    return text.count("待") + text.count("已") >= 3


def _is_formula(text: str) -> bool:
    return bool(
        "=" in text
        and re.search(r"[+\-*/]", text)
        and re.search(r"生成|计算|等于|净利润|总额|金额", text)
    )


def _parameter_clues(text: str) -> list[dict[str, Any]]:
    clues: list[dict[str, Any]] = []
    for match in _FULL_REDUCE.finditer(text):
        clues.append(
            {
                "type": "full_reduce",
                "threshold": float(match.group("threshold")),
                "reduce": float(match.group("reduce")),
                "text": match.group(0),
            }
        )
    for match in _RATIO.finditer(text):
        clues.append({"type": "ratio", "value": match.group(0), "text": match.group(0)})
    for match in _NUMBER_UNIT.finditer(text):
        start = max(0, match.start() - 12)
        end = min(len(text), match.end() + 12)
        clues.append(
            {
                "type": "number_unit",
                "value": float(match.group("value")),
                "unit": match.group("unit"),
                "context": text[start:end],
            }
        )
    return clues[:8]
