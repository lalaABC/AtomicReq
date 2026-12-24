import assert from 'node:assert/strict'
import test from 'node:test'
import {
  ACCEPTANCE_FIELDS,
  type AcceptanceDraftItem,
  acceptanceExtraKeys,
  buildRequirementPatch,
  createAcceptanceDraft,
  createBlankAcceptanceItem,
  createRequirementEditDraft,
  serializeAcceptanceDraft,
} from '../src/pages/projects/requirementEdit.ts'

const structuredCriterion = {
  seq: 1,
  scenario: '未发货全额退款',
  given: '订单已支付未发货',
  when: '客服提交退款',
  // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），夹具值恒为字符串并非 thenable
  then: '财务复核后原路退回',
  category: 'main',
  audit: { owner: 'finance', code: 'F-01' },
}

const legacyCriterion = {
  title: '旧标题验收',
  text: '旧文本验收',
  category: 'boundary',
  flags: { manual: true },
}

const rawCriterion = { totally_unknown: { nested: [1, 2, 3] } }

const source = {
  name: '订单退款申请',
  description: '旧说明',
  priority: 'P0',
  status: 'included',
  role: '客服',
  terminal: '微信小程序,H5',
  acceptance_overrides: [
    structuredCriterion,
    '字符串验收条款',
    legacyCriterion,
    rawCriterion,
    42,
  ],
  estimate: {
    product: 2,
    design: 1.5,
    frontend: 3.25,
    backend: 4.55,
    test: 2,
    extra_role: 7,
  },
}

function structuredItem(
  draft: ReturnType<typeof createRequirementEditDraft>,
  index = 0,
): Extract<AcceptanceDraftItem, { kind: 'structured' }> {
  const item = draft.acceptance[index]
  assert.equal(item.kind, 'structured')
  return item as Extract<AcceptanceDraftItem, { kind: 'structured' }>
}

test('draft round-trips structured, string, legacy and raw acceptance losslessly', () => {
  const draft = createRequirementEditDraft(source)
  assert.deepEqual(
    serializeAcceptanceDraft(draft.acceptance),
    source.acceptance_overrides,
  )
  assert.deepEqual(
    draft.acceptance.map((item) => item.kind),
    ['structured', 'text', 'structured', 'raw', 'raw'],
  )
})

test('editing only the description sends no acceptance, terminal, estimate, role or name', () => {
  const draft = createRequirementEditDraft(source)
  draft.description = '新说明'
  const patch = buildRequirementPatch(source, draft)
  assert.deepEqual(patch, { description: '新说明' })
  assert.deepEqual(source.acceptance_overrides[0], structuredCriterion)
})

test('editing a string acceptance keeps it a string and leaves object entries untouched', () => {
  const draft = createRequirementEditDraft(source)
  const stringItem = draft.acceptance[1]
  assert.equal(stringItem.kind, 'text')
  if (stringItem.kind === 'text') stringItem.text = '新的字符串验收条款'
  const patch = buildRequirementPatch(source, draft)

  assert.deepEqual(Object.keys(patch), ['acceptance_overrides'])
  assert.deepEqual(patch.acceptance_overrides, [
    structuredCriterion,
    '新的字符串验收条款',
    legacyCriterion,
    rawCriterion,
    42,
  ])
})

test('editing one structured scenario changes only that field and preserves unknown keys', () => {
  const draft = createRequirementEditDraft(source)
  structuredItem(draft).scenario = '新的退款场景'
  const patch = buildRequirementPatch(source, draft)

  assert.deepEqual(Object.keys(patch), ['acceptance_overrides'])
  assert.deepEqual(patch.acceptance_overrides?.[0], {
    ...structuredCriterion,
    scenario: '新的退款场景',
  })
  assert.deepEqual(patch.acceptance_overrides?.slice(1), [
    '字符串验收条款',
    legacyCriterion,
    rawCriterion,
    42,
  ])
})

test('editing given/when/then leaves scenario and every extra field intact', () => {
  for (const field of ['given', 'when', 'then'] as const) {
    const draft = createRequirementEditDraft(source)
    structuredItem(draft)[field] = `新${field}`
    const patch = buildRequirementPatch(source, draft)
    assert.deepEqual(patch.acceptance_overrides?.[0], {
      ...structuredCriterion,
      [field]: `新${field}`,
    })
  }
})

test('legacy title/text objects keep their structure when only scenario is edited', () => {
  const draft = createRequirementEditDraft(source)
  const legacy = structuredItem(draft, 2)
  assert.equal(legacy.scenario, '旧标题验收')
  legacy.scenario = '旧格式的新场景'
  const patch = buildRequirementPatch(source, draft)

  assert.deepEqual(patch.acceptance_overrides?.[2], {
    ...legacyCriterion,
    scenario: '旧格式的新场景',
  })
  assert.equal(Object.hasOwn(patch.acceptance_overrides?.[2], 'given'), false)
  assert.deepEqual(acceptanceExtraKeys(draft.acceptance[2]), [
    'title',
    'text',
    'category',
    'flags',
  ])
})

test('editing a missing field on a legacy title object does not invent scenario', () => {
  const draft = createRequirementEditDraft(source)
  structuredItem(draft, 2).given = '旧格式新增前提'
  const patch = buildRequirementPatch(source, draft)

  assert.deepEqual(patch.acceptance_overrides?.[2], {
    ...legacyCriterion,
    given: '旧格式新增前提',
  })
  assert.equal(
    Object.hasOwn(patch.acceptance_overrides?.[2], 'scenario'),
    false,
  )
})

test('unsupported acceptance values stay verbatim instead of being coerced', () => {
  const draft = createRequirementEditDraft(source)
  draft.description = '只改说明'
  assert.deepEqual(serializeAcceptanceDraft(draft.acceptance).slice(3), [
    rawCriterion,
    42,
  ])
})

test('editing role sends the new value; clearing role sends an empty string', () => {
  const edited = createRequirementEditDraft(source)
  edited.role = '财务复核人'
  assert.deepEqual(buildRequirementPatch(source, edited), {
    role: '财务复核人',
  })

  const cleared = createRequirementEditDraft(source)
  cleared.role = '   '
  assert.deepEqual(buildRequirementPatch(source, cleared), { role: '' })
})

test('clearing description sends an empty string because null means no-op', () => {
  const draft = createRequirementEditDraft(source)
  draft.description = ''
  assert.deepEqual(buildRequirementPatch(source, draft), { description: '' })
})

test('terminal edits send a canonical joined value; clearing sends an empty string', () => {
  const edited = createRequirementEditDraft(source)
  edited.terminals = ['微信小程序', 'PC 管理后台']
  assert.deepEqual(buildRequirementPatch(source, edited), {
    terminal: '微信小程序 / PC 管理后台',
  })

  const cleared = createRequirementEditDraft(source)
  cleared.terminals = []
  assert.deepEqual(buildRequirementPatch(source, cleared), { terminal: '' })

  const reordered = createRequirementEditDraft(source)
  reordered.terminals = ['H5', '微信小程序']
  assert.deepEqual(buildRequirementPatch(source, reordered), {})
})

test('estimate edits keep untouched roles and unknown estimate keys', () => {
  const draft = createRequirementEditDraft(source)
  draft.estimate.backend = '6'
  const patch = buildRequirementPatch(source, draft)

  assert.deepEqual(Object.keys(patch), ['estimate'])
  assert.deepEqual(patch.estimate, {
    ...source.estimate,
    backend: 6,
  })
  assert.equal(source.estimate.backend, 4.55)
})

test('unchanged 4.55 backend hours are not rounded or written back', () => {
  const draft = createRequirementEditDraft(source)
  draft.name = '订单退款申请新版'
  const patch = buildRequirementPatch(source, draft)
  assert.deepEqual(patch, { name: '订单退款申请新版' })
  assert.equal(patch.estimate, undefined)
})

test('deleting every override sends [] and restores inherited acceptance', () => {
  const draft = createRequirementEditDraft(source)
  draft.acceptance = []
  assert.deepEqual(buildRequirementPatch(source, draft), {
    acceptance_overrides: [],
  })
})

test('empty overrides inherit until the user explicitly adds a criterion', () => {
  const inheritedSource = {
    ...source,
    acceptance_overrides: [],
  }
  const untouched = createRequirementEditDraft(inheritedSource)
  untouched.description = '只改说明'
  assert.deepEqual(buildRequirementPatch(inheritedSource, untouched), {
    description: '只改说明',
  })

  const added = createRequirementEditDraft(inheritedSource)
  const criterion = createBlankAcceptanceItem('structured')
  assert.equal(criterion.kind, 'structured')
  if (criterion.kind === 'structured') criterion.scenario = '项目单独验收'
  added.acceptance.push(criterion)
  const patch = buildRequirementPatch(inheritedSource, added)
  assert.deepEqual(Object.keys(patch), ['acceptance_overrides'])
  assert.deepEqual(patch.acceptance_overrides, [
    {
      scenario: '项目单独验收',
      given: '',
      when: '',
      // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），夹具值恒为字符串并非 thenable
      then: '',
    },
  ])
})

test('a new blank acceptance row is not written to the API', () => {
  const draft = createRequirementEditDraft(source)
  draft.acceptance.push(createBlankAcceptanceItem('text'))
  draft.acceptance.push(createBlankAcceptanceItem('structured'))
  draft.description = '只改说明'
  assert.deepEqual(buildRequirementPatch(source, draft), {
    description: '只改说明',
  })
})

test('multiple intentional edits produce exactly the changed top-level fields', () => {
  const draft = createRequirementEditDraft(source)
  draft.name = '  订单退款申请 V2  '
  draft.description = '新说明'
  draft.priority = 'P1'
  draft.status = 'excluded'
  draft.role = '财务'
  draft.terminals = ['PC 管理后台']
  // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），赋值恒为字符串并非 thenable
  structuredItem(draft).then = '财务复核通过后原路退回'
  draft.estimate.product = '3'

  assert.deepEqual(buildRequirementPatch(source, draft), {
    name: '订单退款申请 V2',
    description: '新说明',
    priority: 'P1',
    status: 'excluded',
    role: '财务',
    terminal: 'PC 管理后台',
    acceptance_overrides: [
      {
        ...structuredCriterion,
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），夹具值恒为字符串并非 thenable
        then: '财务复核通过后原路退回',
      },
      '字符串验收条款',
      legacyCriterion,
      rawCriterion,
      42,
    ],
    estimate: {
      ...source.estimate,
      product: 3,
    },
  })
})

test('acceptance fields are exactly scenario/given/when/then', () => {
  assert.deepEqual(
    [...ACCEPTANCE_FIELDS],
    ['scenario', 'given', 'when', 'then'],
  )
  const draft = createRequirementEditDraft(source)
  assert.deepEqual(acceptanceExtraKeys(draft.acceptance[0]), [
    'seq',
    'category',
    'audit',
  ])
  assert.deepEqual(acceptanceExtraKeys(draft.acceptance[1]), [])
  assert.deepEqual(acceptanceExtraKeys(draft.acceptance[3]), [])
})

test('createAcceptanceDraft does not mutate its input', () => {
  const raw = JSON.parse(
    JSON.stringify(source.acceptance_overrides),
  ) as unknown[]
  const before = JSON.stringify(raw)
  const draft = createAcceptanceDraft(raw)
  serializeAcceptanceDraft(draft)
  for (const item of draft) {
    if (item.kind === 'structured') item.scenario = 'changed'
  }
  assert.equal(JSON.stringify(raw), before)
})
