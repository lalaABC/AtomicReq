import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import {
  closureStatusPresentation,
  closureTriggerSpec,
} from '../src/pages/projects/scope-review/closureSignals.ts'

test('闭环已通过但仍有待评估共创工时时，状态胶囊标为待评估工时且不允许绿灯放行', () => {
  const presentation = closureStatusPresentation('closed', 0, 2)
  assert.equal(presentation.label, '待评估工时 2')
  assert.equal(presentation.variant, 'warning')

  const trigger = closureTriggerSpec({
    statusKind: 'closed',
    displayIssuesCount: 0,
    pendingEstimateCount: 2,
  })
  assert.equal(trigger.label, '待评估工时 (2)')
  assert.equal(trigger.hasPopover, true)
})

test('闭环通过且待评估共创工时归零时，显示已闭环·已评估并允许下游放行', () => {
  const presentation = closureStatusPresentation('closed', 0, 0)
  assert.equal(presentation.label, '已闭环 · 已评估')
  assert.equal(presentation.variant, 'success')

  const trigger = closureTriggerSpec({
    statusKind: 'closed',
    displayIssuesCount: 0,
    pendingEstimateCount: 0,
  })
  assert.equal(trigger.label, '已闭环 · 已评估')
})

test('未审查与已变更态明确引导用户主动发起或复审评估', () => {
  assert.equal(closureStatusPresentation('unreviewed', 0).label, '待完善审查')
  assert.equal(closureStatusPresentation('stale', 0).label, '待复审评估')
  assert.equal(
    closureTriggerSpec({
      statusKind: 'unreviewed',
      displayIssuesCount: 0,
      pendingEstimateCount: 1,
    }).label,
    '发起逻辑审查',
  )
  assert.equal(
    closureTriggerSpec({
      statusKind: 'stale',
      displayIssuesCount: 1,
      pendingEstimateCount: 1,
    }).label,
    '待复审评估',
  )
})

test('前端关闭自动闭环审查且新增共创需求时不立即自动算工时', () => {
  const featuresView = readFileSync(
    new URL(
      '../src/pages/projects/ProjectScopeViews/ScopeFeaturesView.tsx',
      import.meta.url,
    ),
    'utf8',
  )
  const closureView = readFileSync(
    new URL(
      '../src/pages/projects/scope-review/ScopeClosureReview.tsx',
      import.meta.url,
    ),
    'utf8',
  )
  const reqHook = readFileSync(
    new URL(
      '../src/pages/projects/agent-panel/useProjectRequirements.ts',
      import.meta.url,
    ),
    'utf8',
  )
  const mindmapCommit = readFileSync(
    new URL('../src/pages/projects/useMindmapCommit.ts', import.meta.url),
    'utf8',
  )

  assert.doesNotMatch(featuresView, /autoReviewEnabled/)
  assert.doesNotMatch(closureView, /autoReviewEnabled/)
  assert.doesNotMatch(
    reqHook,
    /estimateMutation\.mutate\(\s*\{\s*id:\s*created\.id/,
  )
  assert.doesNotMatch(mindmapCommit, /aiEstimateRequirement\(/)
})
