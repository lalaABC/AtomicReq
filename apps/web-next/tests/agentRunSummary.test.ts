import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

// src 里的相对导入是 bundler 风格（无扩展名，由 Vite 解析）。直接用
// node --test 加载 TS 时，ESM 解析要求显式扩展名；这里在测试进程内补全
// 为 .ts，避免为了可测性改动生产代码的导入写法。
registerHooks({
  resolve(
    specifier: string,
    context: { parentURL?: string },
    nextResolve: (specifier: string, context: unknown) => unknown,
  ) {
    if (specifier.startsWith('.') && !/\.[cm]?[jt]s$/.test(specifier)) {
      const candidate = new URL(`${specifier}.ts`, context.parentURL)
      if (existsSync(fileURLToPath(candidate))) {
        return { url: candidate.href, shortCircuit: true }
      }
    }
    return nextResolve(specifier, context)
  },
})

const { runSummary } = await import(
  '../src/pages/projects/agent-panel/helpers.ts'
)

const baseRun = {
  id: 'arun_test',
  project_id: 'prj_test',
  idempotency_key: 'key-test',
  input_text: '做订单管理',
  intent: {},
  assistant_text: null,
  assistant_questions: [],
  model: null,
  error: null,
  created_at: null,
  status: 'pending_review',
}

test('落库回复原文优先于任何兜底文案', () => {
  assert.equal(
    runSummary({ ...baseRun, assistant_text: '模型本轮的真实回复' }),
    '模型本轮的真实回复',
  )
})

test('正常状态没有正文时不再编造罐头话术', () => {
  assert.equal(runSummary({ ...baseRun, status: 'pending_review' }), '')
  assert.equal(runSummary({ ...baseRun, status: 'approved' }), '')
  assert.equal(runSummary({ ...baseRun, status: 'rejected' }), '')
})

test('错误态保留可执行的兜底提示', () => {
  const failed = runSummary({ ...baseRun, status: 'failed', error: 'timeout' })
  assert.match(failed, /本轮装配失败/)
  assert.match(failed, /timeout/)

  const noMatch = runSummary({
    ...baseRun,
    status: 'review_required',
    error: 'No capability template matched',
  })
  assert.match(noMatch, /没有匹配到公司标准能力/)
})
