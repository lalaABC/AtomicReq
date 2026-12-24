/**
 * 需求装配的四个只读工具定义。
 *
 * 工具名来自 requirement-protocol.js 的 READ_ONLY_TOOL_NAMES，注册时按同一
 * 名单装配并校验，避免 Node 发出去的名字与 Python execute_tool 的分发漂移。
 */

import { Type } from 'typebox'
import { READ_ONLY_TOOL_NAMES } from './requirement-protocol.js'

function readOnlyTool(toolClient, name, spec, hooks) {
  return {
    name,
    label: spec.label,
    description: spec.description,
    parameters: Type.Object(spec.properties, { additionalProperties: false }),
    execute: async (_id, params) => {
      if (hooks?.onTool) hooks.onTool(name)
      const result = await toolClient.call(name, params)
      return {
        content: [
          {
            type: 'text',
            text: result.ok
              ? JSON.stringify(result.data)
              : '查询失败：' + result.error,
          },
        ],
        details: { ok: result.ok },
      }
    },
  }
}

const TOOL_SPECS = {
  search_standard_assets: {
    label: '检索公司标准资产',
    description:
      '按客户原话检索公司 L1 行业方案 / L2 功能模块变体 / L3 标准功能，返回精简字段，不含草稿。拿不准资产是否存在时先查再写。',
    properties: {
      query: Type.String({
        description: '客户原话里的关键词，例如「库存盘点」',
      }),
      tier: Type.Optional(
        Type.Union([
          Type.Literal('solution'),
          Type.Literal('module'),
          Type.Literal('atom'),
          Type.Literal('all'),
        ]),
      ),
      limit: Type.Optional(Type.Number({ description: '返回条数，最大 15' })),
    },
  },
  get_asset_detail: {
    label: '展开标准资产详情',
    description:
      '展开某个 L1 行业方案下的模块列表、某个 L2 模块变体的标准功能清单，或某个 L3 标准功能的描述/规则/五维工时/验收要点。',
    properties: {
      tier: Type.Union([
        Type.Literal('solution'),
        Type.Literal('module'),
        Type.Literal('atom'),
      ]),
      code: Type.String({
        description: '资产编码，必须来自检索结果，不得编造',
      }),
    },
  },
  get_atom_dependencies: {
    label: '查询标准功能依赖',
    description:
      '查询最多 10 个标准功能的直接关联依赖（必要/推荐/互斥等与依据），用于提示商务哪些功能通常要配套上。',
    properties: {
      atom_codes: Type.Array(Type.String(), {
        maxItems: 10,
        description: '标准功能编码数组，最多 10 个',
      }),
    },
  },
  inspect_project_scope: {
    label: '查询项目当前范围',
    description:
      '查询当前项目已纳入需求、未采纳候选与已启用规则（按关键词或模块筛选）。增量轮次必须先查，避免重复提议已有需求。',
    properties: {
      query: Type.Optional(
        Type.String({ description: '按名称或编码筛选的关键词' }),
      ),
      module_filter: Type.Optional(
        Type.String({ description: '按模块路径筛选的关键词' }),
      ),
      include_pending: Type.Optional(
        Type.Boolean({ description: '是否包含未采纳候选，默认 true' }),
      ),
    },
  },
  read_project_memories: {
    label: '查阅项目记忆',
    description:
      '只读查询本项目已确认生效的项目档案、已拍板决策、范围红线（明确不做）与已知悉豁免的完整原文。目录里已有索引，需要完整口径时按 id 精确读取；返回的只有 status=active 的生效记忆。',
    properties: {
      ids: Type.Optional(
        Type.Array(Type.String(), {
          maxItems: 20,
          description: '记忆条目 id 数组（来自项目记忆目录），最多 20 个',
        }),
      ),
      scope_keys: Type.Optional(
        Type.Array(Type.String(), {
          description: '主题槽位键数组，如 profile:project',
        }),
      ),
      categories: Type.Optional(
        Type.Array(
          Type.Union([
            Type.Literal('fact'),
            Type.Literal('decision'),
            Type.Literal('exclusion'),
            Type.Literal('waiver'),
            Type.Literal('preference'),
          ]),
          { description: '按类别过滤' },
        ),
      ),
      query: Type.Optional(
        Type.String({ description: '按关键词检索记忆正文' }),
      ),
      limit: Type.Optional(
        Type.Number({ description: '返回条数，默认 10，最大 20' }),
      ),
    },
  },
}

export function createReadOnlyTools(toolClient, hooks) {
  return READ_ONLY_TOOL_NAMES.map((name) => {
    const spec = TOOL_SPECS[name]
    if (!spec) throw new Error(`只读工具注册缺少协议工具：${name}`)
    return readOnlyTool(toolClient, name, spec, hooks)
  })
}
