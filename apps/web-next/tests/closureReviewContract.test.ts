import assert from 'node:assert/strict'
import test from 'node:test'
import { normalizeClosureResult } from '../src/api/closureReview.ts'

test('normalizeClosureResult 完整保留问题指纹、审核轮次与豁免计数', () => {
  const result = normalizeClosureResult({
    status: 'current',
    scope_hash: 'abc123',
    review: {
      scope_hash: 'abc123',
      verdict: 'gaps',
      summary: '还有 1 条待拍板缺口。',
      model: 'mock/model',
      reviewed_at: '2026-12-14T06:00:00+00:00',
      round: 3,
      waived_count: 2,
      issues: [
        {
          title: '依赖的功能不在当前方案中',
          dimension: '前置数据与规则',
          severity: 'clarify',
          requirement_ids: ['pre_1'],
          evidence: '缺少外部后台依赖。',
          suggestion: '确认本期是否不做。',
          suggested_answers: ['本期不开发该外部后台能力'],
          fingerprint: '24d605c6dd30',
        },
      ],
    },
  })

  assert.equal(result.review?.round, 3)
  assert.equal(result.review?.waived_count, 2)
  assert.equal(result.review?.issues[0]?.fingerprint, '24d605c6dd30')
})

test('normalizeClosureResult 兼容缺少指纹与轮次的旧留痕', () => {
  const result = normalizeClosureResult({
    status: 'current',
    scope_hash: 'abc123',
    review: {
      scope_hash: 'abc123',
      verdict: 'closed',
      summary: '已闭环。',
      model: 'mock/model',
      reviewed_at: '2026-12-14T06:00:00+00:00',
      issues: [],
    },
  })

  assert.equal(result.review?.round, null)
  assert.equal(result.review?.waived_count, null)
})
