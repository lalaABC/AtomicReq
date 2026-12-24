/**
 * 规则可调参数的业务化展示。
 *
 * 后端 parameter_schema 可能是标准 JSON Schema 包装
 * （{type:'object', properties:{...}}），也可能是页面早期保存的扁平字段映射
 * （{key:{description}}）。这里统一归一化，只把业务可读的信息交给表格，
 * 不把 type/properties 等内部字段和 JSON 字面量暴露给业务用户。
 */

export type ParamDisplayRow = Record<string, unknown> & {
  id: string
  key: string
  value: string
  meta: string
  description: string
}

type BusinessRuleLike = {
  default_params?: Record<string, unknown> | null
  parameter_schema?: Record<string, unknown> | null
}

type ParamFieldSchema = {
  type?: string
  description?: string
  enum?: unknown[]
  items?: { type?: string; enum?: unknown[] }
  minimum?: number
  maximum?: number
}

const PARAM_SCHEMA_KEYWORDS = new Set([
  'type',
  'properties',
  'required',
  'additionalProperties',
  'title',
  'description',
  '$schema',
  '$id',
  'definitions',
  '$defs',
])

const PARAM_KEY_META: Record<string, { label: string; unit?: string }> = {
  permission_code: { label: '所需权限编码' },
  fields: { label: '涉及的字段清单' },
  retention_days: { label: '审计日志保留天数', unit: '天' },
  from_states: { label: '允许的起始状态' },
  to_states: { label: '允许的目标状态' },
  max_scope: { label: '允许的最大数据范围' },
  batch_limit: { label: '单次导出最大行数', unit: '行' },
  formats: { label: '允许的文件格式' },
  error_policy: { label: '导入错误处理方式' },
  threshold: { label: '触发阈值' },
  allow_self_approval: { label: '允许申请人自审' },
  channels: { label: '通知渠道' },
  key_field: { label: '幂等键字段' },
  allow_partial: { label: '允许部分支付' },
  allow_over_refund: { label: '允许超额退款' },
  reason_required: { label: '退款原因必填' },
  soft_delete: { label: '使用软删除' },
  cascade: { label: '级联处理关联数据' },
  max_page_size: { label: '单页最大条数', unit: '条' },
  scope: { label: '可访问数据范围' },
  version_field: { label: '版本号字段' },
  unique_keys: { label: '业务唯一键' },
  throttle_seconds: { label: '通知节流时长', unit: '秒' },
  conflict_policy: { label: '同步冲突处理方式' },
}

const PARAM_VALUE_LABELS: Record<string, Record<string, string>> = {
  channels: {
    in_app: '站内通知',
    sms: '短信',
    wechat: '企业微信',
    email: '邮件',
    push: '推送',
  },
  permission_code: {
    'module:operate': '模块操作权限',
    'data:export': '数据导出权限',
  },
  max_scope: { department: '本部门' },
  scope: { self_or_department: '本人或本部门', department: '本部门' },
  error_policy: {
    abort: '整批回滚',
    skip: '跳过错误行',
    collect: '汇总错误报告',
  },
  conflict_policy: {
    source_wins: '源数据优先',
    target_wins: '目标数据优先',
    manual: '人工处理',
  },
  key_field: { payment_no: '支付单号' },
  version_field: { updated_at: '更新时间' },
  formats: { xlsx: 'Excel', csv: 'CSV' },
}

function asParamFieldSchema(value: unknown): ParamFieldSchema | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as ParamFieldSchema
}

export function extractParamSchemaFields(
  schema: Record<string, unknown>,
): Record<string, unknown> {
  const properties = schema.properties
  if (
    properties &&
    typeof properties === 'object' &&
    !Array.isArray(properties)
  ) {
    return properties as Record<string, unknown>
  }
  return Object.fromEntries(
    Object.entries(schema).filter(([key]) => !PARAM_SCHEMA_KEYWORDS.has(key)),
  )
}

function labelParamValue(key: string, value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number') {
    const unit = PARAM_KEY_META[key]?.unit
    return unit ? `${value}${unit}` : String(value)
  }
  if (typeof value === 'string') {
    return PARAM_VALUE_LABELS[key]?.[value] ?? value
  }
  return ''
}

function formatParamValue(key: string, value: unknown): string {
  if (value === null || value === undefined) return '未设置'
  if (Array.isArray(value)) {
    if (!value.length) return '未预置'
    const parts = value
      .map((item) => labelParamValue(key, item))
      .filter(Boolean)
    return parts.length ? parts.join('、') : ''
  }
  if (typeof value === 'object') return ''
  return labelParamValue(key, value)
}

function paramRangeText(field: ParamFieldSchema): string {
  const min = typeof field.minimum === 'number' ? field.minimum : null
  const max = typeof field.maximum === 'number' ? field.maximum : null
  if (min !== null && max !== null) return `${min}–${max}`
  if (min !== null) return `不小于 ${min}`
  if (max !== null) return `不大于 ${max}`
  return ''
}

/**
 * 只把数据里真实存在的约束翻译成中文；无法推导时返回空串，
 * 由表格隐藏该单元格，不用占位文案冒充业务说明。
 */
function formatParamMeta(
  key: string,
  field: ParamFieldSchema | null,
  legacyDescription = '',
): string {
  const description =
    typeof field?.description === 'string'
      ? field.description.trim()
      : legacyDescription
  if (description) return description

  const label = PARAM_KEY_META[key]?.label ?? ''
  if (!field) return label

  const enumValues = Array.isArray(field.enum) ? field.enum : null
  const itemEnum =
    field.type === 'array' && Array.isArray(field.items?.enum)
      ? field.items.enum
      : null
  const enumSource = enumValues ?? itemEnum
  if (enumSource) {
    const values = enumSource
      .map((item) => labelParamValue(key, item))
      .filter(Boolean)
      .join(' / ')
    if (!values) return label
    const prefix =
      field.type === 'array' ? `${label || '多选'}（可多选）` : label
    return prefix ? `${prefix}：${values}` : `可选：${values}`
  }

  if (field.type === 'array') return label ? `${label}（可多选）` : '可多选'
  if (field.type === 'object') return label || '结构化配置'
  if (field.type === 'boolean') return label || '开关（是 / 否）'
  if (field.type === 'integer' || field.type === 'number') {
    const range = paramRangeText(field)
    if (range) return label ? `${label}（${range}）` : `数字（${range}）`
    return label || '数字'
  }
  if (field.type === 'string') return label || '文本'
  return label
}

export function extractParamRows(rule: BusinessRuleLike): ParamDisplayRow[] {
  const defaults = rule.default_params ?? {}
  const fields = extractParamSchemaFields(rule.parameter_schema ?? {})
  const keys = Array.from(
    new Set([...Object.keys(defaults), ...Object.keys(fields)]),
  )
  return keys.map((key) => {
    const rawField = fields[key]
    const field = asParamFieldSchema(rawField)
    const legacyDescription =
      typeof rawField === 'string' ? rawField.trim() : ''
    return {
      id: key,
      key,
      value: formatParamValue(key, defaults[key]),
      meta: formatParamMeta(key, field, legacyDescription),
      description:
        typeof field?.description === 'string'
          ? field.description.trim()
          : legacyDescription,
    }
  })
}

/**
 * 编辑保存时保留原 JSON Schema 的 type/enum/minimum 等约束，只覆盖说明文字，
 * 避免把结构化参数退化成仅 description 的扁平字段。
 */
export function mergeParamSchemaField(
  base: unknown,
  description: string,
): Record<string, unknown> | null {
  const next =
    base && typeof base === 'object' && !Array.isArray(base)
      ? { ...(base as Record<string, unknown>) }
      : {}
  if (description) next.description = description
  else delete next.description
  return Object.keys(next).length ? next : null
}
