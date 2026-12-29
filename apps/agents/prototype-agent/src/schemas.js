/**
 * 原型规划工具共享的参数 Schema（页面清单与跨页共用组件）。
 */

import { Type } from 'typebox'

export const PlanPageSchema = Type.Object({
  id: Type.String({
    pattern: '^[AMCT]\\d{2}$',
    description: '页面编号，如 A01（后台）/ M01（移动）/ C01（大屏）',
  }),
  name: Type.String({ description: '中文页面名称' }),
  module: Type.String({ description: '所属模块，用于导航分组' }),
  channel: Type.Optional(
    Type.Union([
      Type.Literal('admin'),
      Type.Literal('mobile'),
      Type.Literal('screen'),
    ]),
  ),
  purpose: Type.Optional(
    Type.String({ description: '页面核心任务与布局要点' }),
  ),
  navHidden: Type.Optional(
    Type.Boolean({
      description: '为 true 时不进侧栏/底栏导航，如登录页、详情页',
    }),
  ),
  tabLabel: Type.Optional(
    Type.String({
      description: '移动端底部 Tab 短标签（2~4 字），如 首页 / 订单 / 我的',
    }),
  ),
  tabOrder: Type.Optional(
    Type.Number({
      description:
        '移动端底部 Tab 顺序（数字越小越靠左，首页为 1，我的/个人中心放末尾）',
    }),
  ),
  icon: Type.Optional(
    Type.String({
      description: '语义 Lucide 图标名，如 home / list / user-round',
    }),
  ),
})

export const SharedComponentSchema = Type.Object({
  id: Type.String({
    description:
      '共用组件英文短横线标识，如 entity-header / item-card / status-badge / share-card / detail-sheet',
  }),
  name: Type.String({
    description: '中文组件名称，如 实体头卡 / 业务列表卡片 / 详情弹层',
  }),
  kind: Type.Optional(
    Type.String({
      description:
        '组件类型：block（区块） / card（卡片） / overlay（弹层） / util（交互工具）',
    }),
  ),
  usedBy: Type.Optional(
    Type.Array(Type.String(), {
      description:
        '复用该组件的页面 ID 列表，如 ["M01", "M02"] 或 ["A01", "A02"]',
    }),
  ),
  props: Type.Optional(
    Type.String({
      description:
        '调用方式或参数签名，如 ProtoKit.render("item-card", item) 或 data-component="entity-header"',
    }),
  ),
  description: Type.Optional(
    Type.String({ description: '组件职责与复用说明' }),
  ),
})
