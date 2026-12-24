/**
 * 新建项目表单的纯模型：业务端角色矩阵、派生字段与首轮上下文文案。
 *
 * 矩阵一行 = 业务角色 + 终端 + 必选/可选（替代早期「业务端 / 适用终端 / 用户群体」
 * 三段平铺多选），避免同一件事在三个地方各选一遍。这里只放纯函数，便于单测。
 *
 * 落库口径不变：`endpoints` 仍是终端名的扁平数组（后端 schema 就是 list[str]），
 * 角色与必选/可选写进 `initial_brief` 的【项目上下文】，交给 AI 沟通台首轮使用。
 */

/** 本期是否纳入该业务端：纳入 / 不做。（2026-12-04 龙哥：必选/可选让人自己选没必要，去掉） */
export type RoleRequirement = 'required' | 'off'

export type RoleRow = {
  id: string
  /** 业务端名 */
  role: string
  /** 该端对应的用户群体，仅作说明 */
  users: string
  /** 该端可用的终端 */
  terminals: string[]
  /** 本期纳入方式 */
  requirement: RoleRequirement
  /** 已选终端；requirement 为 off 时无意义 */
  selectedTerminals: string[]
}

/** 终端口径与后端/资产库保持一致，顺序即派生 endpoints 的顺序。 */
export const TERMINALS = [
  'PC Web 管理后台',
  '微信小程序',
  '员工端小程序',
  '客户 H5',
  '原生 App',
  '数据大屏',
] as const

/** 默认矩阵：与改造前的默认勾选等价（平台管理端 + 用户端 / PC Web + 微信小程序）。 */
export const DEFAULT_ROLE_ROWS: RoleRow[] = [
  {
    id: 'platform-admin',
    role: '平台总后台',
    users: '平台运营 / 平台管理员 / 财务 / 管理层',
    terminals: ['PC Web 管理后台'],
    requirement: 'required',
    selectedTerminals: ['PC Web 管理后台'],
  },
  {
    id: 'merchant',
    role: '商户·门店端',
    users: '商户·商家 / 一线业务人员',
    terminals: ['微信小程序', '原生 App', '客户 H5'],
    requirement: 'off',
    selectedTerminals: ['微信小程序'],
  },
  {
    id: 'staff',
    role: '员工·督导端',
    users: '内部员工·服务人员 / 一线业务人员',
    terminals: ['员工端小程序', '微信小程序', '原生 App'],
    requirement: 'off',
    selectedTerminals: ['员工端小程序'],
  },
  {
    id: 'customer',
    role: '客户端',
    users: '终端用户·会员',
    terminals: ['微信小程序', '原生 App', '客户 H5'],
    requirement: 'required',
    selectedTerminals: ['微信小程序'],
  },
  {
    id: 'dashboard',
    role: '数据大屏',
    users: '管理层',
    terminals: ['数据大屏'],
    requirement: 'off',
    selectedTerminals: ['数据大屏'],
  },
  {
    id: 'open-platform',
    role: '开放平台·第三方',
    users: '第三方·外部协作方',
    terminals: ['PC Web 管理后台'],
    requirement: 'off',
    selectedTerminals: ['PC Web 管理后台'],
  },
]

/** 旧表单的「业务端」名 → 矩阵行 id；用于把解析结果映射回矩阵。 */
const LEGACY_PORTAL_TO_ROW: Record<string, string> = {
  平台管理端: 'platform-admin',
  商户端: 'merchant',
  用户端: 'customer',
  员工端: 'staff',
  数据大屏: 'dashboard',
  开放平台·第三方: 'open-platform',
}

/** 旧表单的「用户群体」名 → 矩阵行 id；一个群体可能同时落在两个端上。 */
const LEGACY_USER_GROUP_TO_ROWS: Record<string, string[]> = {
  平台运营: ['platform-admin'],
  平台管理员: ['platform-admin'],
  财务: ['platform-admin'],
  管理层: ['platform-admin'],
  商户·商家: ['merchant'],
  一线业务人员: ['merchant', 'staff'],
  内部员工·服务人员: ['staff'],
  终端用户·会员: ['customer'],
  第三方·外部协作方: ['open-platform'],
}

export function activeRows(rows: RoleRow[]): RoleRow[] {
  return rows.filter((row) => row.requirement !== 'off')
}

/** 派生落库用的 endpoints：已纳入各端所选终端的并集，按 TERMINALS 规范顺序去重。 */
export function deriveEndpoints(rows: RoleRow[]): string[] {
  const picked = new Set<string>()
  for (const row of activeRows(rows)) {
    for (const terminal of row.selectedTerminals) picked.add(terminal)
  }
  return TERMINALS.filter((terminal) => picked.has(terminal))
}

/** 派生业务端名（写进首轮上下文，不落库字段）。 */
export function derivePortals(rows: RoleRow[]): string[] {
  return activeRows(rows).map((row) => row.role)
}

/** 矩阵的一行文字，用于首轮上下文。 */
export function describeRow(row: RoleRow): string {
  return `${row.role}（${row.selectedTerminals.join(' / ')}）`
}

export function describeMatrix(rows: RoleRow[]): string {
  return activeRows(rows).map(describeRow).join('；')
}

/** 提交前的问题清单；为空才允许创建。 */
export function matrixIssues(rows: RoleRow[]): string[] {
  const issues: string[] = []
  const active = activeRows(rows)
  if (active.length === 0) {
    issues.push('至少纳入一个业务端')
    return issues
  }
  for (const row of active) {
    if (row.selectedTerminals.length === 0) {
      issues.push(`「${row.role}」已纳入但还没选终端`)
    }
  }
  return issues
}

/** 自定义业务端：可用全部终端，默认纳入但由用户补选终端。 */
export function createCustomRoleRow(role: string): RoleRow {
  return {
    id: `custom-${role}`,
    role,
    users: '自定义业务端',
    terminals: [...TERMINALS],
    requirement: 'required',
    selectedTerminals: [],
  }
}

export type ParsedBrief = {
  portals: string[]
  endpoints: string[]
  userGroups: string[]
}

/**
 * 把「解析结果」映射到矩阵。解析仍然只产出旧的扁平三段（业务端 / 终端 / 用户群体），
 * 这里负责落到矩阵上：
 * - 业务端或用户群体命中 → 纳入；都没命中 → 不做
 * - 终端按各端允许范围分配，某端一个都没匹配上就保留它原有的选择
 * - 认不出的业务端名 → 追加一行自定义业务端
 */
export function applyParsedBriefToMatrix(
  parsed: ParsedBrief,
  rows: RoleRow[],
): RoleRow[] {
  const requiredIds = new Set<string>()
  const impliedIds = new Set<string>()
  const customRoles: string[] = []

  for (const portal of parsed.portals) {
    const rowId = LEGACY_PORTAL_TO_ROW[portal]
    if (rowId) requiredIds.add(rowId)
    else if (portal.trim()) customRoles.push(portal.trim())
  }
  for (const group of parsed.userGroups) {
    for (const rowId of LEGACY_USER_GROUP_TO_ROWS[group] ?? []) {
      impliedIds.add(rowId)
    }
  }

  const wantedEndpoints = new Set(parsed.endpoints)
  const next = rows.map((row) => {
    const isWanted = requiredIds.has(row.id) || impliedIds.has(row.id)
    if (!isWanted) {
      return { ...row, requirement: 'off' as RoleRequirement }
    }
    const matched = row.terminals.filter((terminal) =>
      wantedEndpoints.has(terminal),
    )
    return {
      ...row,
      requirement: 'required' as RoleRequirement,
      selectedTerminals: matched.length > 0 ? matched : row.selectedTerminals,
    }
  })

  for (const role of customRoles) {
    if (next.some((row) => row.role === role)) continue
    next.push({
      ...createCustomRoleRow(role),
      selectedTerminals: TERMINALS.filter((terminal) =>
        wantedEndpoints.has(terminal),
      ),
    })
  }
  return next
}

/** 首轮上下文：把表单采集到的结构化信息拼成一段文本，随 initial_brief 落库。 */
export function composeStructuredBrief(params: {
  customerName: string
  industry: string
  roleMatrix: RoleRow[]
  techStack: string[]
  rawBrief: string
}): string {
  const meta: string[] = []
  if (params.customerName.trim())
    meta.push(`客户名称：${params.customerName.trim()}`)
  if (params.industry.trim()) meta.push(`所属行业：${params.industry.trim()}`)
  const matrix = describeMatrix(params.roleMatrix)
  if (matrix) meta.push(`业务端角色矩阵：${matrix}`)
  if (params.techStack.length > 0)
    meta.push(`技术栈偏好：${params.techStack.join(' + ')}`)

  const parts: string[] = []
  if (meta.length > 0) parts.push(`【项目上下文】${meta.join('；')}`)
  if (params.rawBrief.trim()) parts.push(params.rawBrief.trim())
  return parts.join('\n')
}
