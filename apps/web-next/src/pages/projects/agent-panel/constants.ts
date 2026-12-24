export const PAGE_SIZE = 50

export const PROMPT_STARTERS = [
  {
    title: '粘贴客户微信原话拆需求',
    desc: '直接把客户聊天记录发过来，自动识别核心功能与待确认点',
    prompt:
      '客户说想做一个小程序商城，支持商品展示、微信支付、会员积分和售后退款，后台需要订单管理和库存预警。请帮我拆解为标准功能并给出待确认问题。',
  },
  {
    title: '按生鲜冷链 B2B 配送起盘',
    desc: '结合行业标准方案，快速拆解订货、冷库拣货、排线与签收',
    prompt:
      '客户是生鲜冷链配送企业，需要B2B商户端下单、支持账期授信、仓库按温区波次拣货、司机端配送路线与电子签收。请匹配标准资产并列出差异项。',
  },
  {
    title: '补充审批流与权限口径',
    desc: '明确组织多角色审批节点、数据隔离范围与超时催办规则',
    prompt:
      '需要增加采购与费用报销多级审批流，金额超5万需总经理会签，超时24小时自动催办升级，不同分公司数据相互隔离。',
  },
] as const

export const MANUAL_ACTIONS = [
  { value: 'create', label: '新增 / 创建' },
  { value: 'view_list', label: '查看列表' },
  { value: 'view_detail', label: '查看详情' },
  { value: 'export', label: '导出' },
  { value: 'import', label: '导入' },
  { value: 'approve', label: '审批' },
  { value: 'notify', label: '通知' },
  { value: 'sync', label: '同步' },
  { value: 'edit', label: '编辑' },
  { value: 'delete', label: '删除' },
  { value: 'refund', label: '退款' },
  { value: 'pay', label: '支付' },
]

export const MANUAL_OBJECTS = [
  '订单',
  '商品',
  '客户',
  '会员',
  '门店',
  '库存',
  '仓库',
  '采购',
  '数据',
  '合同',
  '工单',
  '任务',
  '报表',
  '消息',
]

export const QUICK_REWRITES = [
  { label: '新增订单', text: '客户要新增订单记录，字段包括订单号、数量。' },
  { label: '查看订单', text: '客户要查看订单列表，列包括订单号、状态。' },
  { label: '导出订单', text: '客户要导出订单数据。' },
]

export const PERMISSION_PRESETS = [
  '管理员',
  '内部员工',
  '所有登录用户',
  '仅本人',
] as const

export const PRIORITY_OPTIONS = [
  { value: 'P0', label: 'P0 · 核心必做' },
  { value: 'P1', label: 'P1 · 重要' },
  { value: 'P2', label: 'P2 · 常规' },
]

export const TERMINAL_SELECT_OPTIONS = [
  { value: 'auto', label: '自动推断（按功能与模块）' },
  { value: '移动端', label: '移动端' },
  { value: 'PC后台', label: 'PC后台' },
  { value: '数据大屏', label: '数据大屏' },
]

export type CustomRuleItem = {
  id: string
  name: string
  statement: string
}

export type {
  ConfirmationQuestionOption,
  ConfirmationQuestionState,
} from '../../../api/confirmation'
