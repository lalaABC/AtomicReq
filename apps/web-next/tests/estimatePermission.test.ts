import assert from 'node:assert/strict'
import test from 'node:test'
import {
  ESTIMATE_EDIT_PERMISSION,
  hasPermission,
} from '../src/api/permissions.ts'
import { isEstimatePending } from '../src/pages/projects/projectMeta.ts'

test('工时编辑入口只对持有 estimate.edit 的账号开放', () => {
  assert.equal(ESTIMATE_EDIT_PERMISSION, 'estimate.edit')
  assert.equal(
    hasPermission({ permissions: ['estimate.edit'] }, 'estimate.edit'),
    true,
  )
  assert.equal(
    hasPermission({ permissions: ['scope.edit'] }, 'estimate.edit'),
    false,
  )
  assert.equal(hasPermission({ permissions: [] }, 'estimate.edit'), false)
  assert.equal(hasPermission({ permissions: null }, 'estimate.edit'), false)
  assert.equal(hasPermission(null, 'estimate.edit'), false)
  assert.equal(hasPermission(undefined, 'estimate.edit'), false)
})

test('库外共创功能工时为空才算「待 AI 生成」', () => {
  // 绿地需求、工时为空：AI 还没回填。
  assert.equal(
    isEstimatePending({ atom_version_id: null, estimate_total: 0 }),
    true,
  )
  assert.equal(
    isEstimatePending({ atom_version_id: null, estimate_total: null }),
    true,
  )
  // 已回填：不再标记。
  assert.equal(
    isEstimatePending({ atom_version_id: null, estimate_total: 28 }),
    false,
  )
  // 标准功能工时由资产库决定，空值也不算待生成。
  assert.equal(
    isEstimatePending({ atom_version_id: 'ver-1', estimate_total: 0 }),
    false,
  )
  assert.equal(isEstimatePending(null), false)
  assert.equal(isEstimatePending(undefined), false)
})
