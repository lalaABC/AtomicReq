import assert from 'node:assert/strict'
import test from 'node:test'
import {
  agentReviewQueueKey,
  projectKey,
  reviewsKey,
} from '../src/api/queryKeys.ts'
import { shouldApplyReviewerPose } from '../src/pages/projects/projectMeta.ts'
import {
  effectiveWorkspaceTab,
  visibleWorkspaceTabs,
  WORKSPACE_TAB_LABELS,
  WORKSPACE_TABS,
} from '../src/shell/router.ts'

test('对客演示隐藏「产物目录」「定稿与管理」标签，内部态 6 个标签全在', () => {
  assert.deepEqual(visibleWorkspaceTabs(true), [
    'scope',
    'mindmap',
    'doc',
    'proto',
  ])
  assert.ok(!visibleWorkspaceTabs(true).includes('artifacts'))
  assert.ok(!visibleWorkspaceTabs(true).includes('review'))
  assert.deepEqual(visibleWorkspaceTabs(false), WORKSPACE_TABS)
})

test('演示态停在隐藏标签时回落到功能清单，其余标签不变', () => {
  assert.equal(effectiveWorkspaceTab('review', true), 'scope')
  assert.equal(effectiveWorkspaceTab('artifacts', true), 'scope')
  assert.equal(effectiveWorkspaceTab('review', false), 'review')
  assert.equal(effectiveWorkspaceTab('artifacts', false), 'artifacts')
  for (const tab of ['scope', 'mindmap', 'doc', 'proto'] as const) {
    assert.equal(effectiveWorkspaceTab(tab, true), tab, tab)
  }
})

test('6 个标签文案固定', () => {
  assert.deepEqual(WORKSPACE_TAB_LABELS, {
    scope: '功能清单',
    mindmap: '结构导图',
    doc: '需求文档',
    proto: '页面原型',
    artifacts: '产物目录',
    review: '定稿与管理',
  })
})

test('评审人姿态：仅 reviewer 在待审/评审阶段自动收起左栏', () => {
  assert.equal(shouldApplyReviewerPose('reviewer', 'pending_review'), true)
  assert.equal(shouldApplyReviewerPose('reviewer', 'review'), true)
  assert.equal(shouldApplyReviewerPose('pm', 'pending_review'), false)
  assert.equal(shouldApplyReviewerPose('reviewer', 'scope'), false)
  assert.equal(shouldApplyReviewerPose('admin', 'review'), false)
})

test('跨组件共用查询键保持同一形状（失效一侧必须命中读取一侧）', () => {
  assert.deepEqual(projectKey('p1'), ['project', 'p1'])
  assert.deepEqual(agentReviewQueueKey('p1'), ['agent-review-queue', 'p1'])
  assert.deepEqual(reviewsKey('p1'), ['reviews', 'p1'])
})
