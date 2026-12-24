import assert from 'node:assert/strict'
import test from 'node:test'
import {
  fetchScopeExportPreview,
  generateScopeDocument,
} from '../src/pages/projects/scope/scopeApi.ts'

Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: { getItem: () => null },
})

test('当前版与历史版只读预览按受众和版本隔离', async (t) => {
  const fetch = t.mock.method(globalThis, 'fetch', async () =>
    Response.json({
      views: { document: null },
      generation: { status: 'empty' },
    }),
  )
  const current = await fetchScopeExportPreview('项目/测试', 'customer')
  assert.equal(current.views.document, null)
  assert.equal(current.generation.status, 'empty')
  await fetchScopeExportPreview('项目/测试', 'internal', '版本/01')
  const urls = fetch.mock.calls.map((call) => {
    const [input, init] = call.arguments
    assert.equal(init.method ?? 'GET', 'GET')
    return new URL(input, 'http://localhost')
  })
  assert.equal(urls.length, 2)
  assert.equal(
    urls[0].pathname,
    '/api/v1/projects/%E9%A1%B9%E7%9B%AE%2F%E6%B5%8B%E8%AF%95/export/preview',
  )
  assert.deepEqual(Object.fromEntries(urls[0].searchParams), {
    audience: 'customer',
  })
  assert.deepEqual(Object.fromEntries(urls[1].searchParams), {
    audience: 'internal',
    version_id: '版本/01',
  })
})

test('客户确认的正式版带资料指纹，确认冲突不自动重试', async (t) => {
  const fetch = t.mock.method(globalThis, 'fetch', async () =>
    Response.json(
      { error: { code: 'SOURCE_CHANGED', message: '需求已更新，请重新确认' } },
      { status: 409 },
    ),
  )
  await assert.rejects(
    generateScopeDocument('p1', {
      phase: 'final',
      confirmed: true,
      source_hash: 'a'.repeat(64),
    }),
    /需求已更新，请重新确认/,
  )
  assert.equal(fetch.mock.calls.length, 1)
  const [url, init] = fetch.mock.calls[0].arguments
  assert.equal(url, '/api/v1/projects/p1/documents/generate')
  assert.equal(init.method, 'POST')
  assert.deepEqual(JSON.parse(init.body), {
    phase: 'final',
    confirmed: true,
    source_hash: 'a'.repeat(64),
  })
})

test('生成初稿明确是按清单或已生成原型的版本', async (t) => {
  const fetch = t.mock.method(globalThis, 'fetch', async () =>
    Response.json(
      { status: 'generating', version_id: 'job-1' },
      { status: 202 },
    ),
  )
  assert.deepEqual(
    await generateScopeDocument('p1', { phase: 'draft', confirmed: false }),
    { status: 'generating', version_id: 'job-1' },
  )
  const [, init] = fetch.mock.calls[0].arguments
  assert.deepEqual(JSON.parse(init.body), { phase: 'draft', confirmed: false })
})
