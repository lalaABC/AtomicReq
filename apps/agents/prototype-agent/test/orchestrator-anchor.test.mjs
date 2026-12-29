/**
 * 单元测试：编排器每端锚点页拆分、结构骨架提取与三阶段状态事件输出。
 */

import assert from 'node:assert/strict'
import test from 'node:test'
import { getIntOrFallback } from '../../shared/src/guard-rules.js'
import {
  agentIdForPage,
  extractAnchorSkeleton,
  promptWithTimeout,
  runConcurrentGeneration,
  slicePromptForPage,
  splitAnchorAndRest,
} from '../src/orchestrator.js'

test('splitAnchorAndRest 按三端分组提取每端第 1 页为锚点并保留其余页面顺序', () => {
  const pages = ['A01', 'A02', 'M01', 'C01', 'M02', 'A03', 'C02']
  const { anchors, rest } = splitAnchorAndRest(pages)
  assert.deepEqual(anchors, ['A01', 'M01', 'C01'])
  assert.deepEqual(rest, ['A02', 'M02', 'A03', 'C02'])
})

test('splitAnchorAndRest 兼容空数组、单端单页与显式 channel 对象', () => {
  assert.deepEqual(splitAnchorAndRest([]), { anchors: [], rest: [] })
  assert.deepEqual(splitAnchorAndRest(['A01', 'M01']), {
    anchors: ['A01', 'M01'],
    rest: [],
  })
  const objRes = splitAnchorAndRest([
    { id: 'P01', channel: 'screen' },
    { id: 'P02', channel: 'screen' },
    { id: 'P03', channel: 'mobile' },
  ])
  assert.deepEqual(
    objRes.anchors.map((x) => x.id),
    ['P01', 'P03'],
  )
  assert.deepEqual(
    objRes.rest.map((x) => x.id),
    ['P02'],
  )
})

test('splitAnchorAndRest 跳过 navHidden 或登录注册页，选首个主业务页作为锚点', () => {
  const res = splitAnchorAndRest([
    { id: 'M00', channel: 'mobile', navHidden: true, title: '登录注册' },
    { id: 'M01', channel: 'mobile', title: '首页' },
    { id: 'M02', channel: 'mobile', title: '订单列表' },
    { id: 'A00', channel: 'admin', title: '管理员登录' },
    { id: 'A01', channel: 'admin', title: '工作台' },
  ])
  assert.deepEqual(
    res.anchors.map((x) => x.id),
    ['M01', 'A01'],
  )
  assert.deepEqual(
    res.rest.map((x) => x.id),
    ['M00', 'M02', 'A00'],
  )
})

test('extractAnchorSkeleton 移除脚本与样式、tbody 仅保留首行并折叠空白与截断 2400 字', () => {
  const html = `
    <!DOCTYPE html>
    <html>
      <head>
        <style>
          body { color: #111; }
          .card { padding: 16px; }
        </style>
      </head>
      <body>
        <main data-region="table">
          <table class="data-table">
            <thead><tr><th>单号</th><th>状态</th></tr></thead>
            <tbody>
              <tr><td>ORD-001</td><td>已发货</td></tr>
              <tr><td>ORD-002</td><td>待审</td></tr>
              <tr><td>ORD-003</td><td>已完成</td></tr>
            </tbody>
          </table>
        </main>
        <script>
          const secret = 'heavy script logic';
          console.log(secret);
        </script>
      </body>
    </html>
  `
  const skeleton = extractAnchorSkeleton(html)
  assert.ok(!skeleton.includes('<script'), '不应包含 script 标签')
  assert.ok(!skeleton.includes('<style'), '不应包含 style 标签')
  assert.ok(skeleton.includes('ORD-001'), '应保留 tbody 首行示例')
  assert.ok(!skeleton.includes('ORD-002'), '不应保留 tbody 后续示例行')
  assert.ok(!skeleton.includes('ORD-003'), '不应保留 tbody 后续示例行')
  assert.ok(!/\s{2,}/.test(skeleton), '应折叠多余空白')

  const oversized = `<section data-region="hero">${'A'.repeat(4000)}</section>`
  assert.equal(extractAnchorSkeleton(oversized).length, 2400)
  assert.equal(extractAnchorSkeleton('   '), '')
})

test('runConcurrentGeneration 先并发跑锚点再注入同端骨架跑其余页，并输出 STARTED/WRITTEN/FAILED 事件', async () => {
  const prevStructured = process.env.PROTOTYPE_AGENT_STRUCTURED
  process.env.PROTOTYPE_AGENT_STRUCTURED = '1'

  const emitted = []
  const callOrder = []
  const seenSkeletons = new Map()
  const seenGuides = new Map()

  try {
    await assert.rejects(
      () =>
        runConcurrentGeneration({
          name: '冷链调度系统',
          prompt: [
            '- [A01] 订单总览（PC 管理后台 · 模块：订单中心）',
            '- [A02] 异常工单（PC 管理后台 · 模块：订单中心）',
            '- [M01] 司机任务（移动端 · 模块：配送端）',
            '- [M02] 签收上报（移动端 · 模块：配送端）',
          ].join('\n'),
          approvedPages: ['A01', 'A02', 'M01', 'M02'],
          concurrency: 2,
          _deps: {
            runThemeStage: async () => {},
            readThemeCss: async () => ':root { --primary: #2563eb; }',
            readComponentsGuide: async () =>
              '共享组件：entity-header / item-card',
            writeStructured: (line) => emitted.push(line),
            finalizeConfig: async () => ({ ok: true, data: {} }),
            generateSinglePage: async ({
              pageId,
              componentsGuide,
              anchorSkeleton,
              onSuccess,
            }) => {
              callOrder.push(pageId)
              seenSkeletons.set(pageId, anchorSkeleton)
              seenGuides.set(pageId, componentsGuide)
              if (pageId === 'M02') {
                throw new Error('模拟生成超时')
              }
              const html = `<main data-region="${pageId}-main"><div class="card-${pageId}">${pageId}</div></main>`
              const data = {
                id: pageId,
                title: pageId,
                channel: pageId.startsWith('M') ? 'mobile' : 'admin',
                module: '测试模块',
                htmlBytes: html.length,
                regions: [`${pageId}-main`],
                route: { id: pageId, path: `./pages/${pageId}.html` },
              }
              onSuccess(data, html)
              return { data, html }
            },
          },
        }),
      /模拟生成超时/,
    )
  } finally {
    if (prevStructured === undefined)
      delete process.env.PROTOTYPE_AGENT_STRUCTURED
    else process.env.PROTOTYPE_AGENT_STRUCTURED = prevStructured
  }

  // 锚点页 A01/M01 必须先于其余页 A02/M02 执行
  assert.deepEqual(callOrder.slice(0, 2).sort(), ['A01', 'M01'])
  assert.deepEqual(callOrder.slice(2).sort(), ['A02', 'M02'])

  // 锚点页自身不注入骨架；同端其余页注入同端锚点骨架
  assert.equal(seenSkeletons.get('A01'), '')
  assert.equal(seenSkeletons.get('M01'), '')
  assert.ok(seenSkeletons.get('A02').includes('card-A01'))
  assert.ok(!seenSkeletons.get('A02').includes('card-M01'))
  assert.ok(seenSkeletons.get('M02').includes('card-M01'))
  assert.equal(seenGuides.get('A01'), '共享组件：entity-header / item-card')
  assert.equal(seenGuides.get('M01'), '共享组件：entity-header / item-card')

  // 验证三态结构化事件
  const started = emitted
    .filter((l) => l.startsWith('@@PAGE_STARTED@@'))
    .map((l) => JSON.parse(l.slice('@@PAGE_STARTED@@'.length)))
  const written = emitted
    .filter((l) => l.startsWith('@@PAGE_WRITTEN@@'))
    .map((l) => JSON.parse(l.slice('@@PAGE_WRITTEN@@'.length)))
  const failed = emitted
    .filter((l) => l.startsWith('@@PAGE_FAILED@@'))
    .map((l) => JSON.parse(l.slice('@@PAGE_FAILED@@'.length)))

  assert.equal(started.length, 4)
  assert.equal(started.find((e) => e.id === 'A01')?.title, '订单总览')
  assert.equal(started.find((e) => e.id === 'A01')?.module, '订单中心')
  assert.equal(written.length, 3)
  assert.equal(failed.length, 1)
  assert.equal(failed[0].id, 'M02')
  assert.equal(failed[0].error, '模拟生成超时')
})

test('runConcurrentGeneration 将阶段 1 的 sessionSnapshot 透传给并发单页用于会话 Fork', async () => {
  const fakeSnapshot = [
    {
      type: 'session',
      version: 3,
      id: 's1',
      timestamp: '2026-01-01',
      cwd: '/tmp',
    },
    {
      type: 'message',
      id: 'm1',
      parentId: null,
      timestamp: '2026-01-01',
      message: { role: 'user', content: 'theme' },
    },
  ]
  const receivedSnapshots = new Map()

  await runConcurrentGeneration({
    name: '鸡蛋价格',
    prompt: '- [M01] 价格看板\n- [M02] 价格说明\n- [M03] 门店联系',
    approvedPages: ['M01', 'M02', 'M03'],
    concurrency: 3,
    _deps: {
      runThemeStage: async () => ({
        sessionSnapshot: fakeSnapshot,
      }),
      readThemeCss: async () => ':root { --primary: #c2410c; }',
      readComponentsGuide: async () => 'ProtoKit.DATA',
      writeStructured: () => {},
      finalizeConfig: async () => ({ ok: true, data: {} }),
      generateSinglePage: async ({ pageId, sessionSnapshot, onSuccess }) => {
        receivedSnapshots.set(pageId, sessionSnapshot)
        const html = `<main data-region="${pageId}">${pageId}</main>`
        const data = {
          id: pageId,
          title: pageId,
          channel: 'mobile',
          module: '鸡蛋价格',
          htmlBytes: html.length,
          regions: [pageId],
          route: {
            id: pageId,
            path: `./pages/mobile/${pageId.toLowerCase()}.html`,
          },
        }
        onSuccess(data, html)
        return { data, html }
      },
    },
  })

  for (const pid of ['M01', 'M02', 'M03']) {
    assert.deepEqual(receivedSnapshots.get(pid), fakeSnapshot)
  }
})

test('agentIdForPage 按端正确路由至移动端/管理端/大屏子智能体', () => {
  assert.equal(agentIdForPage('M01'), 'prototype-mobile-agent')
  assert.equal(agentIdForPage('A01'), 'prototype-admin-agent')
  assert.equal(agentIdForPage('T01'), 'prototype-admin-agent')
  assert.equal(agentIdForPage('C01'), 'prototype-screen-agent')
  assert.equal(agentIdForPage('P01', 'screen'), 'prototype-screen-agent')
  assert.equal(agentIdForPage('P02', 'mobile'), 'prototype-mobile-agent')
})

test('slicePromptForPage 为单页裁剪无关页面并保留项目上下文与本页归属条款', () => {
  const fullPrompt = [
    '项目概述：校园教务与在线课程服务平台，核心角色包括学员、讲师、教务管理员。',
    '已纳入项目需求明细（共 4 条，优先紧扣对应功能点）：',
    '- [课程中心 / mobile] 课程首页：轮播与推荐课程试听',
    '- [课程中心 / mobile] 课程大纲与目录查看',
    '- [课程中心 / mobile] 学员在线收藏与学习进度同步',
    '- [订单中心 / admin] 订单审核：退费与发票核销后台流程',
    '- [数据大屏 / screen] 校区营收驾驶舱：实时看板监控',
    '页面布局参考：\n- [M01] 课程首页\n- [A01] 订单审核\n- [C01] 校区营收驾驶舱',
    '已确认生成范围（页：M01,A01,C01）：\n请只生成范围内页面',
  ].join('\n')

  const sliced = slicePromptForPage(fullPrompt, {
    id: 'M01',
    title: '课程首页',
    module: '课程中心',
    channel: 'mobile',
  })
  assert.ok(sliced.includes('校园教务'), '应保留项目总体背景')
  assert.ok(sliced.includes('轮播与推荐课程试听'), '应保留本模块本页匹配需求')
  assert.ok(!sliced.includes('退费与发票核销'), '应裁剪无关端的明细项')
  assert.ok(!sliced.includes('- [A01]'), '应裁剪其他页面的清单条目')
  assert.ok(
    !sliced.includes('已确认生成范围（页：'),
    '应省略重复的全量范围尾巴',
  )
})

test('runConcurrentGeneration 按端独立流水线推进：快端锚点完成后不等待慢端锚点', async () => {
  const timeline = []
  await runConcurrentGeneration({
    name: '多端独立流',
    prompt: '- [M01] 移动首\n- [M02] 移动次\n- [C01] 大屏首',
    approvedPages: ['M01', 'M02', 'C01'],
    concurrency: 3,
    _deps: {
      runThemeStage: async () => ({ sessionSnapshot: null, skillKind: '' }),
      readThemeCss: async () => ':root {}',
      readComponentsGuide: async () => '',
      writeStructured: () => {},
      finalizeConfig: async () => ({ ok: true, data: {} }),
      generateSinglePage: async ({ pageId, onSuccess }) => {
        timeline.push(`start:${pageId}`)
        await new Promise((r) => setTimeout(r, pageId === 'C01' ? 120 : 15))
        timeline.push(`end:${pageId}`)
        const data = {
          id: pageId,
          title: pageId,
          channel: pageId.startsWith('C') ? 'screen' : 'mobile',
          module: '测试',
          htmlBytes: 120,
          regions: ['main'],
          route: { id: pageId, path: `./${pageId}.html` },
        }
        onSuccess(data, `<main data-region="main">${pageId}</main>`)
        return { data, html: `<main data-region="main">${pageId}</main>` }
      },
    },
  })

  assert.ok(
    timeline.indexOf('start:M02') < timeline.indexOf('end:C01'),
    `M02 应在慢锚点 C01 结束前启动（实际时序：${timeline.join(' -> ')}）`,
  )
})

test('runConcurrentGeneration 部分页面失败时发射 @@PARTIAL_FAILED@@ 且 finalizeConfig 携带 dropPages', async () => {
  const prevStructured = process.env.PROTOTYPE_AGENT_STRUCTURED
  process.env.PROTOTYPE_AGENT_STRUCTURED = '1'
  const emitted = []
  const finalizePayloads = []

  try {
    await assert.rejects(
      () =>
        runConcurrentGeneration({
          name: '部分成功原型',
          prompt: '- [A01] 后台概览\n- [M01] 移动首页\n- [M02] 移动详情',
          approvedPages: ['A01', 'M01', 'M02'],
          concurrency: 2,
          _deps: {
            runThemeStage: async () => ({
              sessionSnapshot: null,
              skillKind: '',
            }),
            readThemeCss: async () => ':root {}',
            readComponentsGuide: async () => '',
            writeStructured: (line) => emitted.push(line),
            finalizeConfig: async (payload) => {
              finalizePayloads.push(payload)
              return { ok: true, data: { viewer: '/index.html' } }
            },
            generateSinglePage: async ({ pageId, onSuccess }) => {
              if (pageId === 'M02') {
                throw new Error('SINGLE_PAGE_TIMEOUT: 单页超时')
              }
              const ch = pageId.startsWith('A') ? 'admin' : 'mobile'
              const data = {
                id: pageId,
                title: pageId,
                channel: ch,
                module: '核心',
                htmlBytes: 100,
                regions: ['main'],
                route: {
                  id: pageId,
                  path: `./pages/${ch}/${pageId.toLowerCase()}.html`,
                },
              }
              onSuccess(data, `<main data-region="main">${pageId}</main>`)
              return { data, html: `<main data-region="main">${pageId}</main>` }
            },
          },
        }),
      /SINGLE_PAGE_TIMEOUT/,
    )

    const partialLine = emitted.find((line) =>
      line.startsWith('@@PARTIAL_FAILED@@'),
    )
    assert.ok(partialLine, '存在已成功页面时必须输出 @@PARTIAL_FAILED@@')
    const parsed = JSON.parse(partialLine.replace('@@PARTIAL_FAILED@@', ''))
    assert.deepEqual(parsed.failedPages, ['M02'])
    assert.equal(finalizePayloads.length, 1)
    assert.deepEqual(finalizePayloads[0].dropPages, ['M02'])
    assert.deepEqual(finalizePayloads[0].routes.map((r) => r.id).sort(), [
      'A01',
      'M01',
    ])
  } finally {
    if (prevStructured === undefined)
      delete process.env.PROTOTYPE_AGENT_STRUCTURED
    else process.env.PROTOTYPE_AGENT_STRUCTURED = prevStructured
  }
})

test('promptWithTimeout 超时触发 session.abort 并抛出明确错误', async () => {
  let aborted = false
  const fakeSession = {
    prompt: () => new Promise(() => {}),
    abort: async () => {
      aborted = true
    },
  }
  await assert.rejects(
    () => promptWithTimeout(fakeSession, 'test prompt', 40),
    /SINGLE_PAGE_TIMEOUT/,
  )
  assert.equal(aborted, true)
})

test('runConcurrentGeneration 在 @@PAGE_WRITTEN@@ / @@PAGE_FAILED@@ 上报 thinkingLevel 且硬规则配置项可读取', async () => {
  assert.equal(getIntOrFallback('prototype.pageConcurrency', 1), 5)
  assert.equal(getIntOrFallback('prototype.pageTimeoutSeconds', 10), 85)
  assert.equal(getIntOrFallback('prototype.bridgeCallTimeoutSeconds', 10), 30)
  assert.equal(getIntOrFallback('prototype.notExist', 42), 42)

  const prevStructured = process.env.PROTOTYPE_AGENT_STRUCTURED
  process.env.PROTOTYPE_AGENT_STRUCTURED = '1'
  const emitted = []
  try {
    await assert.rejects(
      () =>
        runConcurrentGeneration({
          name: '思考强度追踪',
          prompt: '- [M01] 首页\n- [A01] 后台',
          approvedPages: ['M01', 'A01'],
          concurrency: 2,
          _deps: {
            runThemeStage: async () => ({
              sessionSnapshot: null,
              skillKind: '',
            }),
            readThemeCss: async () => ':root {}',
            readComponentsGuide: async () => '',
            writeStructured: (line) => emitted.push(line),
            finalizeConfig: async () => ({ ok: true, data: {} }),
            generateSinglePage: async ({ pageId, onSuccess }) => {
              if (pageId === 'A01') {
                const err = new Error('页面 A01 失败')
                err.agentMeta = {
                  agentId: 'prototype-admin-agent',
                  model: 'deepseek-flash',
                  thinkingLevel: 'off',
                }
                throw err
              }
              const data = {
                id: 'M01',
                title: '首页',
                channel: 'mobile',
                module: '门户',
                htmlBytes: 120,
                regions: ['main'],
                agentId: 'prototype-mobile-agent',
                model: 'deepseek-flash',
                thinkingLevel: 'low',
                route: { id: 'M01', path: './pages/mobile/m01.html' },
              }
              onSuccess(data, '<main data-region="main">M01</main>')
              return { data, html: '<main data-region="main">M01</main>' }
            },
          },
        }),
      /页面 A01 失败/,
    )

    const writtenLine = emitted.find((line) =>
      line.startsWith('@@PAGE_WRITTEN@@'),
    )
    const failedLine = emitted.find((line) =>
      line.startsWith('@@PAGE_FAILED@@'),
    )
    assert.ok(writtenLine && failedLine)
    assert.equal(
      JSON.parse(writtenLine.replace('@@PAGE_WRITTEN@@', '')).thinkingLevel,
      'low',
    )
    assert.equal(
      JSON.parse(failedLine.replace('@@PAGE_FAILED@@', '')).thinkingLevel,
      'off',
    )
  } finally {
    if (prevStructured === undefined)
      delete process.env.PROTOTYPE_AGENT_STRUCTURED
    else process.env.PROTOTYPE_AGENT_STRUCTURED = prevStructured
  }
})
