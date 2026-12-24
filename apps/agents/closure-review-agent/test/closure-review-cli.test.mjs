/**
 * 项目方案闭环审核 Node 契约回归。
 *
 * 只验证失败前置校验与提示词契约，不触及真实模型：
 * 缺少 scope 时 CLI 必须在模型初始化前直接返回 ok:false。
 */

import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const CLI = path.resolve(HERE, '..', 'src', 'closure-review-cli.js')
const PROMPT = path.resolve(HERE, '..', 'prompts', 'closure-review.md')

test('缺少 scope 时在模型调用前拒绝', () => {
  const result = spawnSync(process.execPath, [CLI], {
    input: JSON.stringify({ model: 'mock/should-not-run' }),
    encoding: 'utf8',
    timeout: 30000,
  })
  assert.equal(result.status, 0, result.stderr)
  const body = JSON.parse(result.stdout.trim())
  assert.equal(body.ok, false)
  assert.match(body.error, /scope/)
  assert.equal(body.model, '')
})

test('审核提示词声明提交工具、三种结论与禁止编造 requirement id', () => {
  const prompt = fs.readFileSync(PROMPT, 'utf8')
  assert.match(prompt, /submit_closure_review/)
  for (const verdict of ['closed', 'gaps', 'insufficient']) {
    assert.match(prompt, new RegExp(verdict))
  }
  assert.match(prompt, /requirement_ids/)
  assert.match(prompt, /suggested_answers/)
  assert.match(prompt, /严禁编造/)
  assert.match(prompt, /存在未解决的.*blocker.*clarify.*不得判.*closed/)
})
