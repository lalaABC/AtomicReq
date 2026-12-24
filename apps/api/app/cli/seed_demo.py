from __future__ import annotations

import json

from sqlmodel import Session

from app.cli.seed_demo_helpers import (
    ensure_project,
    seed_atoms,
    seed_deliverables,
    seed_requirements,
)
from app.core.actor import Actor
from app.core.db import create_all, engine
from app.core.tenancy import ensure_default_tenant, init_db
from app.schemas.atom import AtomCreate
from app.services import family_service

ACTOR = Actor(user_id="seed", tenant_id="", role="admin", name="Seed")


def _atom(**kwargs) -> AtomCreate:
    return AtomCreate(**kwargs)


ATOMS = [
    _atom(
        code="REQ-EC-REFUND",
        name="订单退款",
        aliases=["退款", "售后退款", "原路退回"],
        module_path="电商/订单/售后",
        domain="电商",
        statement="已支付订单在未发货前，买家可发起全额退款，系统按原支付渠道原路退回。",
        scope={"terminals": ["小程序", "H5"], "roles": ["买家", "客服"]},
        rules=["仅未发货订单可退", "退款金额不得超过实付金额", "退款成功后订单状态变为已退款"],
        exclusions=["已发货订单走售后/退货流程", "虚拟商品不支持无理由退款"],
        estimate={"product": 2, "design": 1, "frontend": 4, "backend": 8, "test": 4},
        acceptance=[
            {
                "scenario": "未发货订单退款成功",
                "given": "订单已支付且未发货",
                "when": "买家提交全额退款",
                "then": "订单变为已退款，支付渠道原路退回，库存回滚",
                "category": "main",
            },
            {
                "scenario": "已发货订单退款被拦截",
                "given": "订单已发货",
                "when": "买家尝试发起退款",
                "then": "系统拒绝并提示走售后流程",
                "category": "exception",
            },
        ],
        variant={
            "key": "refund_mode",
            "name": "退款方式",
            "options": ["原路退回", "退到余额"],
            "default_value": "原路退回",
            "estimate_delta": {"backend": 3},
        },
    ),
    _atom(
        code="REQ-EC-COUPON",
        name="优惠券",
        aliases=["满减券", "折扣券", "优惠"],
        module_path="电商/营销/优惠券",
        domain="电商",
        statement="运营可创建满减或折扣券，买家在结算时选择可用券并实时抵扣。",
        scope={"terminals": ["小程序", "PC"], "roles": ["运营", "买家"]},
        rules=["单笔订单限用一张券", "券不可叠加", "过期自动失效", "退款时券按规则返还"],
        exclusions=["不与会员价叠加", "不适用于虚拟商品"],
        estimate={"product": 3, "design": 2, "frontend": 6, "backend": 10, "test": 5},
        acceptance=[
            {
                "scenario": "满减券结算抵扣",
                "given": "买家持有一张满100减20券",
                "when": "订单金额达到100元并选择该券",
                "then": "应付金额减少20元，券状态变为已使用",
                "category": "main",
            },
            {
                "scenario": "过期券不可用",
                "given": "券已过期",
                "when": "买家在结算页查看可用券",
                "then": "过期券不出现在可用列表",
                "category": "boundary",
            },
        ],
        variant={
            "key": "coupon_type",
            "name": "券类型",
            "options": ["满减", "折扣"],
            "default_value": "满减",
            "estimate_delta": {"frontend": 2, "backend": 3},
        },
    ),
    _atom(
        code="REQ-EC-POINTS",
        name="会员积分",
        aliases=["积分", "积分抵扣", "会员权益"],
        module_path="电商/会员/积分",
        domain="电商",
        statement="买家每笔已完成订单按实付金额获得积分，积分可在下单时抵扣现金。",
        scope={"terminals": ["小程序"], "roles": ["买家", "运营"]},
        rules=["每100元实付金额获得1积分", "积分抵扣不超过订单金额10%", "退款时扣回对应积分"],
        exclusions=["运费不积分", "积分不可提现"],
        estimate={"product": 2, "design": 1, "frontend": 3, "backend": 6, "test": 3},
        acceptance=[
            {
                "scenario": "订单完成后发放积分",
                "given": "订单已完成且实付100元",
                "when": "系统完成订单结算",
                "then": "买家账户增加1积分并生成积分流水",
                "category": "main",
            },
            {
                "scenario": "积分抵扣上限",
                "given": "订单金额100元，买家持有1000积分",
                "when": "买家选择最大积分抵扣",
                "then": "最多抵扣10元，剩余积分保留",
                "category": "boundary",
            },
        ],
    ),
    _atom(
        code="REQ-EC-SKU",
        name="商品SKU",
        aliases=["规格", "多规格", "SKU"],
        module_path="电商/商品/SKU",
        domain="电商",
        statement="商家可为商品维护多规格SKU，包含规格组合、价格、库存和编码。",
        scope={"terminals": ["商家后台"], "roles": ["商家"]},
        rules=["SKU编码唯一", "库存扣减以SKU为单位", "下架SKU不可下单"],
        exclusions=["不做多仓库库存"],
        estimate={"product": 3, "design": 2, "frontend": 6, "backend": 10, "test": 5},
        acceptance=[
            {
                "scenario": "维护两规格SKU",
                "given": "商品有颜色和尺码两个规格",
                "when": "商家保存4个SKU组合",
                "then": "每个SKU独立维护价格、库存和编码",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-EC-CART",
        name="购物车",
        aliases=["加购", "购物袋"],
        module_path="电商/交易/购物车",
        domain="电商",
        statement="买家可将商品加入购物车，按店铺分组结算，支持修改数量和删除。",
        scope={"terminals": ["小程序"], "roles": ["买家"]},
        rules=["同一SKU合并数量", "库存不足时提示", "跨店商品分开结算"],
        exclusions=["不做游客购物车"],
        estimate={"product": 2, "design": 1, "frontend": 5, "backend": 6, "test": 3},
        acceptance=[
            {
                "scenario": "重复加购合并数量",
                "given": "购物车已有SKU A 1件",
                "when": "买家再次加入同一SKU",
                "then": "购物车中SKU A数量变为2",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-EDU-BOOKING",
        name="课程预约",
        aliases=["约课", "排期预约"],
        module_path="教育/课程/预约",
        domain="教育",
        statement="学员可选择课程排期并预约名额，预约成功后生成上课凭证。",
        scope={"terminals": ["小程序"], "roles": ["学员", "教务"]},
        rules=["名额满后不可预约", "开课前2小时可取消", "缺席不退还课时"],
        exclusions=["不做直播上课能力"],
        estimate={"product": 3, "design": 2, "frontend": 6, "backend": 8, "test": 4},
        acceptance=[
            {
                "scenario": "预约有名额的课程",
                "given": "课程排期剩余3个名额",
                "when": "学员提交预约",
                "then": "预约成功，名额减1，生成上课凭证",
                "category": "main",
            },
            {
                "scenario": "满员后预约被拒绝",
                "given": "课程排期名额为0",
                "when": "学员提交预约",
                "then": "系统拒绝并提示已满员",
                "category": "exception",
            },
        ],
        variant={
            "key": "deposit_required",
            "name": "是否收定金",
            "type": "boolean",
            "default_value": False,
            "estimate_delta": {"backend": 4},
        },
    ),
    _atom(
        code="REQ-EDU-EXAM",
        name="题库组卷",
        aliases=["组卷", "抽题", "试卷"],
        module_path="教育/考试/组卷",
        domain="教育",
        statement="教师可按知识点和题型从题库抽题组卷，生成试卷和答题卡。",
        scope={"terminals": ["PC后台"], "roles": ["教师", "教务"]},
        rules=["题目难度比例可配置", "同一试卷不重复抽题", "组卷结果可保存为模板"],
        exclusions=["不做自动阅卷"],
        estimate={"product": 4, "design": 2, "frontend": 6, "backend": 12, "test": 6},
        acceptance=[
            {
                "scenario": "按知识点自动组卷",
                "given": "题库中某知识点有50道题",
                "when": "教师设置抽10道并生成试卷",
                "then": "试卷包含10道不重复题目并生成答题卡",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-MED-PATIENT",
        name="患者建档",
        aliases=["患者档案", "建档"],
        module_path="医疗/患者/建档",
        domain="医疗",
        statement="医护人员可为患者建立档案，记录基本信息、过敏史和随访标签。",
        scope={"terminals": ["PC后台"], "roles": ["医生", "护士"]},
        rules=["身份证号唯一", "敏感字段脱敏展示", "修改留痕"],
        exclusions=["不接院内HIS"],
        estimate={"product": 3, "design": 2, "frontend": 5, "backend": 8, "test": 4},
        acceptance=[
            {
                "scenario": "新建患者档案",
                "given": "患者身份证号未建档",
                "when": "医护人员提交建档信息",
                "then": "档案创建成功，身份证号脱敏展示",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-MED-APPOINTMENT",
        name="预约挂号",
        aliases=["挂号", "号源", "预约"],
        module_path="医疗/门诊/挂号",
        domain="医疗",
        statement="患者可选择科室、医生和时段完成预约挂号，并在线支付挂号费。",
        scope={"terminals": ["小程序"], "roles": ["患者", "导诊"]},
        rules=["同一时段不可重复预约", "号源实时扣减", "取消后号源释放"],
        exclusions=["不做医保结算"],
        estimate={"product": 4, "design": 2, "frontend": 7, "backend": 12, "test": 6},
        acceptance=[
            {
                "scenario": "选择号源完成挂号",
                "given": "医生某时段有剩余号源",
                "when": "患者选择该时段并支付挂号费",
                "then": "挂号成功，号源减1，生成就诊凭证",
                "category": "main",
            }
        ],
        variant={
            "key": "payment_mode",
            "name": "支付方式",
            "options": ["在线支付", "到院支付"],
            "default_value": "在线支付",
            "estimate_delta": {"backend": 3},
        },
    ),
    _atom(
        code="REQ-BIZ-APPROVAL",
        name="审批流",
        aliases=["审批", "工作流", "多级审批"],
        module_path="企业服务/流程/审批",
        domain="企业服务",
        statement="管理员可配置多级审批流，业务单据按条件自动流转并记录审批意见。",
        scope={"terminals": ["PC后台", "钉钉"], "roles": ["发起人", "审批人", "管理员"]},
        rules=["审批人按角色、部门或金额条件匹配", "驳回后回到发起人", "审批记录不可删除"],
        exclusions=["不做跨系统审批"],
        estimate={"product": 4, "design": 2, "frontend": 8, "backend": 14, "test": 6},
        acceptance=[
            {
                "scenario": "金额触发两级审批",
                "given": "审批流配置金额大于1万需两级审批",
                "when": "发起人提交1.5万报销单",
                "then": "单据依次流转到两级审批人",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-BIZ-RBAC",
        name="权限角色",
        aliases=["RBAC", "角色权限", "数据范围"],
        module_path="企业服务/权限/角色",
        domain="企业服务",
        statement="管理员可创建角色并分配菜单、按钮和数据范围权限，用户可绑定多个角色。",
        scope={"terminals": ["PC后台"], "roles": ["管理员"]},
        rules=["权限变更即时生效", "数据范围按组织树过滤", "超级管理员不受限制"],
        exclusions=["不做字段级权限（二期）"],
        estimate={"product": 3, "design": 2, "frontend": 6, "backend": 10, "test": 5},
        acceptance=[
            {
                "scenario": "角色授权后菜单可见",
                "given": "角色已分配订单菜单权限",
                "when": "绑定该角色的用户登录",
                "then": "用户可见订单菜单且不可见未授权菜单",
                "category": "main",
            }
        ],
    ),
    _atom(
        code="REQ-LOCAL-REDEEM",
        name="门店核销",
        aliases=["核销", "扫码核销", "到店消费"],
        module_path="本地生活/交易/核销",
        domain="本地生活",
        statement="顾客到店出示核销码，店员扫码后完成订单核销并记录核销人和时间。",
        scope={"terminals": ["商家小程序"], "roles": ["店员", "顾客"]},
        rules=["核销码一次有效", "过期不可核销", "核销后不可撤销"],
        exclusions=["不做线下POS对接"],
        estimate={"product": 2, "design": 1, "frontend": 4, "backend": 6, "test": 3},
        acceptance=[
            {
                "scenario": "有效核销码完成核销",
                "given": "订单未核销且核销码在有效期内",
                "when": "店员扫码核销",
                "then": "订单变为已核销并记录核销人和时间",
                "category": "main",
            },
            {
                "scenario": "重复核销被拒绝",
                "given": "订单已核销",
                "when": "店员再次扫码",
                "then": "系统提示已核销，不重复扣减",
                "category": "exception",
            },
        ],
    ),
]


def seed() -> dict:
    create_all()
    summary = {"atoms_created": 0, "atoms_existing": 0, "requirements_created": 0, "test_cases": 0}
    with Session(engine) as session:
        init_db(session)
        tenant = ensure_default_tenant(session)
        global ACTOR
        ACTOR = Actor(user_id="seed", tenant_id=tenant.id, role="admin", name="Seed")
        families = family_service.ensure_families(session, ACTOR)
        version_by_code = seed_atoms(session, ACTOR, ATOMS, families, summary)
        project, created = ensure_project(session, ACTOR)
        if created:
            seed_requirements(session, ACTOR, project, version_by_code, summary)
        seed_deliverables(session, ACTOR, project, version_by_code, summary)
    return summary


def main() -> None:
    print(json.dumps(seed(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
