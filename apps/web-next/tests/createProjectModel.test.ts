import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyParsedBriefToMatrix,
  composeStructuredBrief,
  createCustomRoleRow,
  DEFAULT_ROLE_ROWS,
  deriveEndpoints,
  derivePortals,
  describeMatrix,
  matrixIssues,
  type RoleRow,
} from '../src/pages/projects/createProjectModel.ts'

const rowById = (rows: RoleRow[], id: string) => {
  const row = rows.find((item) => item.id === id)
  assert.ok(row, `矩阵里应存在 ${id}`)
  return row
}

test('默认矩阵的落库终端与改造前的默认勾选一致（PC Web 管理后台 + 微信小程序）', () => {
  assert.deepEqual(deriveEndpoints(DEFAULT_ROLE_ROWS), [
    'PC Web 管理后台',
    '微信小程序',
  ])
  assert.deepEqual(derivePortals(DEFAULT_ROLE_ROWS), ['平台总后台', '客户端'])
})

test('不做（off）的业务端不参与派生，终端按规范顺序去重', () => {
  const rows: RoleRow[] = [
    {
      id: 'a',
      role: '甲端',
      users: '',
      terminals: ['微信小程序', '原生 App'],
      requirement: 'required',
      selectedTerminals: ['原生 App', '微信小程序'],
    },
    {
      id: 'b',
      role: '乙端',
      users: '',
      terminals: ['客户 H5'],
      requirement: 'off',
      selectedTerminals: ['客户 H5'],
    },
    {
      id: 'c',
      role: '丙端',
      users: '',
      terminals: ['微信小程序', '客户 H5'],
      requirement: 'required',
      selectedTerminals: ['客户 H5'],
    },
  ]
  // 顺序跟 TERMINALS 走，不是按行或按选择顺序
  assert.deepEqual(deriveEndpoints(rows), ['微信小程序', '客户 H5', '原生 App'])
  assert.deepEqual(derivePortals(rows), ['甲端', '丙端'])
})

test('矩阵文案写清角色与终端，且不包含不做的端、不再出现必选/可选', () => {
  const text = describeMatrix(DEFAULT_ROLE_ROWS)
  assert.equal(text, '平台总后台（PC Web 管理后台）；客户端（微信小程序）')
  assert.ok(!text.includes('数据大屏'))
  assert.ok(!text.includes('必选') && !text.includes('可选'))
})

test('提交前校验：一个端都没纳入、或纳入却没选终端都要拦下', () => {
  const noneActive = DEFAULT_ROLE_ROWS.map((row) => ({
    ...row,
    requirement: 'off' as const,
  }))
  assert.deepEqual(matrixIssues(noneActive), ['至少纳入一个业务端'])

  const missingTerminals = DEFAULT_ROLE_ROWS.map((row) =>
    row.id === 'customer' ? { ...row, selectedTerminals: [] } : row,
  )
  assert.deepEqual(matrixIssues(missingTerminals), [
    '「客户端」已纳入但还没选终端',
  ])

  assert.deepEqual(matrixIssues(DEFAULT_ROLE_ROWS), [])
})

test('自定义业务端默认可用全部终端，纳入后需用户补选终端', () => {
  const custom = createCustomRoleRow('合作方后台')
  assert.deepEqual(custom.terminals, [
    'PC Web 管理后台',
    '微信小程序',
    '员工端小程序',
    '客户 H5',
    '原生 App',
    '数据大屏',
  ])
  assert.equal(custom.requirement, 'required')
  assert.deepEqual(matrixIssues([...DEFAULT_ROLE_ROWS, custom]), [
    '「合作方后台」已纳入但还没选终端',
  ])
})

test('解析结果映射到矩阵：业务端或用户群体命中即纳入，都没命中不做', () => {
  const next = applyParsedBriefToMatrix(
    {
      portals: ['平台管理端', '商户端', '数据大屏'],
      endpoints: ['PC Web 管理后台', '微信小程序', '原生 App'],
      userGroups: ['平台运营', '内部员工·服务人员', '管理层'],
    },
    DEFAULT_ROLE_ROWS,
  )

  assert.equal(rowById(next, 'platform-admin').requirement, 'required')
  assert.equal(rowById(next, 'merchant').requirement, 'required')
  // 只在用户群体里出现 → 同样纳入（已无「可选」这一档）
  assert.equal(rowById(next, 'staff').requirement, 'required')
  // 业务端与用户群体都没提到 → 不做
  assert.equal(rowById(next, 'customer').requirement, 'off')
  assert.equal(rowById(next, 'open-platform').requirement, 'off')
  // 数据大屏被业务端点到 → 纳入
  assert.equal(rowById(next, 'dashboard').requirement, 'required')
})

test('「管理层」只映射到平台总后台，不会凭空带出数据大屏', () => {
  const next = applyParsedBriefToMatrix(
    { portals: [], endpoints: [], userGroups: ['管理层'] },
    DEFAULT_ROLE_ROWS,
  )
  assert.equal(rowById(next, 'platform-admin').requirement, 'required')
  assert.equal(rowById(next, 'dashboard').requirement, 'off')
})

test('解析出的终端只分配到该端允许的范围；一个都没匹配上就保留原选择', () => {
  const next = applyParsedBriefToMatrix(
    {
      portals: ['商户端', '员工端'],
      endpoints: ['微信小程序', '员工端小程序'],
      userGroups: [],
    },
    DEFAULT_ROLE_ROWS,
  )

  // 商户端允许 微信小程序/原生 App/客户 H5 → 只拿到微信小程序
  assert.deepEqual(rowById(next, 'merchant').selectedTerminals, ['微信小程序'])
  // 员工端允许 员工端小程序/微信小程序/原生 App → 两个都拿到
  assert.deepEqual(rowById(next, 'staff').selectedTerminals, [
    '员工端小程序',
    '微信小程序',
  ])
  // 平台总后台没被提到 → 不做，终端选择不再参与派生
  assert.equal(rowById(next, 'platform-admin').requirement, 'off')

  const unmatched = applyParsedBriefToMatrix(
    { portals: ['商户端'], endpoints: ['数据大屏'], userGroups: [] },
    DEFAULT_ROLE_ROWS,
  )
  assert.deepEqual(rowById(unmatched, 'merchant').selectedTerminals, [
    '微信小程序',
  ])
})

test('解析出认不出的业务端名时追加一行自定义业务端', () => {
  const next = applyParsedBriefToMatrix(
    {
      portals: ['供应商门户'],
      endpoints: ['PC Web 管理后台'],
      userGroups: [],
    },
    DEFAULT_ROLE_ROWS,
  )

  const custom = next.find((row) => row.role === '供应商门户')
  assert.ok(custom, '应追加自定义业务端行')
  assert.equal(custom.requirement, 'required')
  assert.deepEqual(custom.selectedTerminals, ['PC Web 管理后台'])
  // 原有行全部不做了
  assert.deepEqual(
    DEFAULT_ROLE_ROWS.map((row) => rowById(next, row.id).requirement),
    DEFAULT_ROLE_ROWS.map(() => 'off'),
  )
})

test('首轮上下文：结构化信息进【项目上下文】，原话附在后，空字段不留空标签', () => {
  const text = composeStructuredBrief({
    customerName: '某连锁零售企业',
    industry: '零售电商',
    roleMatrix: DEFAULT_ROLE_ROWS,
    techStack: ['Java (Spring Boot)', '微信小程序原生'],
    rawBrief: '希望搭建全国门店订货平台。',
  })

  assert.equal(
    text,
    '【项目上下文】客户名称：某连锁零售企业；所属行业：零售电商；' +
      '业务端角色矩阵：平台总后台（PC Web 管理后台）；客户端（微信小程序）；' +
      '技术栈偏好：Java (Spring Boot) + 微信小程序原生\n希望搭建全国门店订货平台。',
  )

  const sparse = composeStructuredBrief({
    customerName: '  ',
    industry: '',
    roleMatrix: DEFAULT_ROLE_ROWS,
    techStack: [],
    rawBrief: '',
  })
  assert.equal(
    sparse,
    '【项目上下文】业务端角色矩阵：平台总后台（PC Web 管理后台）；客户端（微信小程序）',
  )
})
