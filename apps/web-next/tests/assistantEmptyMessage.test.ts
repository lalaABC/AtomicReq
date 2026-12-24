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

const { buildChatMessages, hasAssistantContent } = await import(
  '../src/pages/projects/agent-panel/chatBuilders.ts'
)

// 一个正常状态、无正文的轮次：runSummary 返回空字符串
const emptyRun = {
  id: 'arun_empty',
  project_id: 'prj_test',
  idempotency_key: 'key-empty',
  input_text: '做订单管理',
  intent: {},
  assistant_text: null,
  assistant_questions: [],
  model: null,
  error: null,
  created_at: null,
  status: 'pending_review',
}

const withText = { ...emptyRun, assistant_text: '有正文回复' }

test('无正文无流程图无候选的助手消息判定为无可展示内容', () => {
  const [userMsg, assistantMsg] = buildChatMessages([emptyRun])
  assert.equal(userMsg.role, 'user')
  assert.equal(assistantMsg.role, 'assistant')
  assert.equal(assistantMsg.text, '')
  assert.equal(hasAssistantContent(assistantMsg, [], false), false)
})

test('有正文的助手消息判定为有内容', () => {
  const [, assistantMsg] = buildChatMessages([withText])
  assert.equal(hasAssistantContent(assistantMsg, [], false), true)
})

test('无正文但有候选清单时判定为有内容', () => {
  const [, assistantMsg] = buildChatMessages([emptyRun])
  assert.equal(hasAssistantContent(assistantMsg, [], true), true)
})

test('无正文但有流程图时判定为有内容', () => {
  const [, assistantMsg] = buildChatMessages([emptyRun])
  assert.equal(
    hasAssistantContent(
      assistantMsg,
      [{ id: 'f1', title: 't', steps: [], mermaidCode: '' }],
      false,
    ),
    true,
  )
})
