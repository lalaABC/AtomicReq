/**
 * 回归测试：日志不能逐 token 断行，且结构化追踪行（PLAN_PAGES / SKILLS_LOADED / PAGE_WRITTEN / RUN_TRACE）正确输出。
 */

import assert from 'node:assert/strict'
import test from 'node:test'
import { attachConsoleTrace } from '../src/session.js'

function fakeSession(loadedSkills) {
  let listener
  const session = {
    subscribe(fn) {
      listener = fn
      return () => {}
    },
  }
  if (loadedSkills) {
    session.__loadedSkills = loadedSkills
  }
  return { session, emit: (event) => listener(event) }
}

test('文本增量拼成一行，plan_check 与 write_page/read 输出结构化追踪行', () => {
  const { session, emit } = fakeSession({
    available: ['ui-admin'],
    custom: ['prototype-agent/cold-chain'],
  })
  let out = ''
  const previous = process.env.PROTOTYPE_AGENT_STRUCTURED
  process.env.PROTOTYPE_AGENT_STRUCTURED = '1'
  try {
    attachConsoleTrace(session, (chunk) => {
      out += chunk
    })
    emit({
      type: 'message_update',
      assistantMessageEvent: { type: 'text_delta', delta: '我先' },
    })
    emit({
      type: 'message_update',
      assistantMessageEvent: { type: 'text_delta', delta: '读取规范' },
    })
    emit({
      type: 'tool_execution_start',
      toolCallId: 'c1',
      toolName: 'read',
      args: { path: 'ui-admin/v1/SKILL.md' },
    })
    emit({
      type: 'tool_execution_end',
      toolCallId: 'c1',
      toolName: 'read',
      isError: false,
      result: { details: { ok: true, skillPath: 'ui-admin/v1/SKILL.md' } },
    })
    emit({
      type: 'tool_execution_start',
      toolCallId: 'c2',
      toolName: 'plan_check',
      args: { pages: [{ id: 'A01', name: '工作台' }] },
    })
    emit({
      type: 'tool_execution_end',
      toolCallId: 'c2',
      toolName: 'plan_check',
      isError: false,
      result: { details: { ok: true } },
    })
    emit({
      type: 'tool_execution_start',
      toolCallId: 'c3',
      toolName: 'write_page',
      args: { id: 'A01', title: '工作台', html: '<main/>' },
    })
    emit({
      type: 'tool_execution_end',
      toolCallId: 'c3',
      toolName: 'write_page',
      isError: false,
      result: {
        details: {
          ok: true,
          data: {
            id: 'A01',
            title: '工作台',
            channel: 'admin',
            htmlBytes: 120,
          },
        },
      },
    })
    emit({
      type: 'message_end',
      message: { role: 'assistant', stopReason: 'stop' },
    })
  } finally {
    if (previous === undefined) delete process.env.PROTOTYPE_AGENT_STRUCTURED
    else process.env.PROTOTYPE_AGENT_STRUCTURED = previous
  }

  const lines = out.split('\n').filter(Boolean)
  assert.ok(lines.some((l) => l.startsWith('@@SKILLS_LOADED@@')))
  assert.ok(lines.includes('我先读取规范'))
  const planLine = lines.find((l) => l.startsWith('@@PLAN_PAGES@@'))
  assert.ok(planLine)
  assert.deepEqual(JSON.parse(planLine.slice('@@PLAN_PAGES@@'.length)).pages, [
    { id: 'A01', name: '工作台' },
  ])
  const pageLine = lines.find((l) => l.startsWith('@@PAGE_WRITTEN@@'))
  assert.ok(pageLine)
  assert.equal(JSON.parse(pageLine.slice('@@PAGE_WRITTEN@@'.length)).id, 'A01')
  const readTrace = lines
    .filter((l) => l.startsWith('@@RUN_TRACE@@'))
    .map((l) => JSON.parse(l.slice('@@RUN_TRACE@@'.length)))
    .find((t) => t.tool === 'read')
  assert.equal(readTrace.skillPath, 'ui-admin/v1/SKILL.md')
})

test('命令行直跑时不输出结构化行', () => {
  const { session, emit } = fakeSession({ available: ['ui-admin'], custom: [] })
  let out = ''
  const previous = process.env.PROTOTYPE_AGENT_STRUCTURED
  delete process.env.PROTOTYPE_AGENT_STRUCTURED
  try {
    attachConsoleTrace(session, (chunk) => {
      out += chunk
    })
    emit({
      type: 'tool_execution_start',
      toolName: 'plan_check',
      args: { pages: [] },
    })
  } finally {
    if (previous !== undefined)
      process.env.PROTOTYPE_AGENT_STRUCTURED = previous
  }
  assert.ok(!out.includes('@@PLAN_PAGES@@'), out)
  assert.ok(!out.includes('@@SKILLS_LOADED@@'), out)
  assert.ok(out.includes('[tool] plan_check'), out)
})
