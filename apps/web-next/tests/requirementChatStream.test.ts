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

// http.ts 的 getToken 读 localStorage；node 测试进程没有浏览器存储
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: {
    getItem: () => null,
    setItem: () => undefined,
    removeItem: () => undefined,
  },
})

const { streamRequirementChat } = await import('../src/api/assembly.ts')

function sse(payload: unknown): string {
  return `data: ${JSON.stringify(payload)}\n\n`
}

async function consumeSse(
  body: string,
  handlers: Parameters<typeof streamRequirementChat>[3],
): Promise<void> {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () =>
    new Response(body, {
      status: 200,
      headers: { 'Content-Type': 'text/event-stream' },
    })
  try {
    await streamRequirementChat(
      'project-1',
      '做一个订单退款',
      'key-1',
      handlers,
    )
  } finally {
    globalThis.fetch = originalFetch
  }
}

const streamBody = [
  sse({ type: 'run', run_id: 'arun_live' }),
  sse({ type: 'delta', text: '你好' }),
  sse({ type: 'done', run: { run: { id: 'arun_live' }, candidates: [] } }),
].join('')

test('run event arrives before delta and carries the live run id', async () => {
  const order: string[] = []

  await consumeSse(streamBody, {
    onRunStart: (runId) => order.push(`run-start:${runId}`),
    onDelta: (text) => order.push(`delta:${text}`),
    onRun: (detail) => {
      order.push(`done:${detail.run.id}`)
    },
  })

  assert.deepEqual(order, [
    'run-start:arun_live',
    'delta:你好',
    'done:arun_live',
  ])
})

test('handlers without onRunStart still consume run/delta/done', async () => {
  const deltas: string[] = []
  let doneRunId = ''

  await consumeSse(streamBody, {
    onDelta: (text) => deltas.push(text),
    onRun: (detail) => {
      doneRunId = detail.run.id
    },
  })

  assert.deepEqual(deltas, ['你好'])
  assert.equal(doneRunId, 'arun_live')
})

test('流在 done 之前结束按失败抛出，且不回调 onRun', async () => {
  const interrupted = [
    sse({ type: 'run', run_id: 'arun_live' }),
    sse({ type: 'delta', text: '说了一半' }),
  ].join('')
  let doneCalled = false
  const deltas: string[] = []

  await assert.rejects(
    () =>
      consumeSse(interrupted, {
        onDelta: (text) => deltas.push(text),
        onRun: () => {
          doneCalled = true
        },
      }),
    (error: unknown) =>
      error instanceof Error &&
      (error as { code?: string }).code === 'STREAM_INTERRUPTED',
  )
  assert.equal(doneCalled, false)
  // 已到达的增量照常交付，失败只发生在流尾
  assert.deepEqual(deltas, ['说了一半'])
})

test('收到 done 的流不抛失败', async () => {
  await assert.doesNotReject(() =>
    consumeSse(streamBody, {
      onDelta: () => undefined,
      onRun: () => undefined,
    }),
  )
})
