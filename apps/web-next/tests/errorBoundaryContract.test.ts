import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { join, relative, sep } from 'node:path'
import test from 'node:test'
import {
  createSingleFlight,
  diagnosticText,
  FEEDBACK_STATUSES,
  FEEDBACK_VARIANTS,
  feedbackCopy,
  hasResetKeyChanged,
  isStreamDisconnected,
} from '../src/shared/errors/feedback-model.ts'

const appRoot = join(import.meta.dirname, '..')
const sharedRoot = join(appRoot, 'src', 'shared')

const read = (path: string) => readFile(join(appRoot, path), 'utf8')

test('异常态固定为八类，每类都有确定的标题与说明', () => {
  assert.deepEqual(
    [...FEEDBACK_STATUSES],
    [
      'loading',
      'empty',
      'filtered-empty',
      'forbidden',
      'not-found',
      'request-error',
      'write-error',
      'stream-disconnected',
    ],
  )
  for (const status of FEEDBACK_STATUSES) {
    const copy = feedbackCopy(status)
    assert.ok(copy.title.trim(), `${status} 必须有确定标题`)
    assert.ok(copy.description.trim(), `${status} 必须有确定说明`)
  }
})

test('八类异常态都登记了渲染形态，新增状态漏登记会直接失败', () => {
  assert.deepEqual(
    Object.keys(FEEDBACK_VARIANTS).sort(),
    [...FEEDBACK_STATUSES].sort(),
    '每一类异常态都必须有且只有一个渲染形态',
  )
  for (const status of FEEDBACK_STATUSES)
    assert.ok(FEEDBACK_VARIANTS[status], `${status} 缺少渲染形态`)
})

test('FeedbackState 是共享层唯一的异常态渲染器', async () => {
  const entries = await readdir(sharedRoot, { recursive: true })
  const tsxFiles = entries
    .filter((entry) => entry.endsWith('.tsx'))
    .map((entry) => join(sharedRoot, entry))
  assert.ok(tsxFiles.length > 0, '共享层必须存在渲染组件')
  const renderers: string[] = []
  for (const file of tsxFiles) {
    const source = await readFile(file, 'utf8')
    if (source.includes('data-feedback-state')) renderers.push(file)
  }
  assert.deepEqual(
    renderers.map((file) => relative(appRoot, file).split(sep).join('/')),
    ['src/shared/ui/FeedbackState.tsx'],
    '异常态区域只能由 FeedbackState 渲染，不能出现第二个渲染器',
  )

  const uiBarrel = await read('src/shared/ui/index.ts')
  assert.match(uiBarrel, /export \{ FeedbackState/)
  assert.doesNotMatch(
    uiBarrel,
    /export \{[^}]*\b(?!FeedbackState)[A-Z][A-Za-z]*State\b/,
    'UI 桶只能导出唯一渲染器',
  )

  const boundarySource = await read('src/shared/errors/ErrorBoundary.tsx')
  assert.match(
    boundarySource,
    /import \{ FeedbackState \} from '\.\.\/ui\/FeedbackState'/,
    '错误边界必须复用 FeedbackState，不得自建异常态外观',
  )
  assert.doesNotMatch(
    boundarySource,
    /import\s*\{[^}]*\b(Banner|EmptyState|Spinner)\b[^}]*\}\s*from/,
    '错误边界不得引入异常态组件，只能复用 FeedbackState',
  )
  assert.doesNotMatch(
    boundarySource,
    /<(Banner|EmptyState|Spinner)\b/,
    '错误边界不得直接渲染异常态组件',
  )
})

test('应用级错误边界包住根渲染', async () => {
  const source = await read('src/main.tsx')
  assert.match(
    source,
    /import \{ ErrorBoundary \} from '\.\/shared\/errors\/ErrorBoundary'/,
  )
  assert.match(
    source,
    /<ErrorBoundary[^>]*scope="app"[\s\S]*?<App \/>[\s\S]*?<\/ErrorBoundary>/,
    'main.tsx 必须用 app 级边界包住 <App />',
  )
})

test('功能级错误边界覆盖页面内容并按账号与路由上下文复位', async () => {
  const source = await read('src/App.tsx')
  assert.match(
    source,
    /import \{ ErrorBoundary \} from '\.\/shared\/errors\/ErrorBoundary'/,
  )
  assert.match(
    source,
    /<ErrorBoundary[\s\S]*?scope="feature"[\s\S]*?\{page\}[\s\S]*?<\/ErrorBoundary>/,
    'App.tsx 必须用 feature 级边界包住页面内容',
  )
  assert.match(source, /resetKeys=\{featureResetKeys\}/)
  assert.match(source, /user\.tenant_id/)
  assert.match(source, /user\.id/)
  assert.match(source, /route\.name/)
})

test('异常态保留诊断信息与无障碍语义', async () => {
  const source = await read('src/shared/ui/FeedbackState.tsx')
  assert.match(source, /<details>/, '必须提供诊断信息折叠区')
  assert.match(source, /<summary>查看诊断信息<\/summary>/)
  assert.match(source, /tabIndex: -1/, '异常态区域必须可编程聚焦')
  assert.match(source, /aria-live="polite"/, '加载态必须使用礼貌播报')
  assert.match(source, /role="status"/)
  assert.match(source, /role="region"/)
  assert.match(source, /'aria-label': resolvedTitle/)
  assert.match(source, /aria-label="已保留内容"/, '旧内容区必须有可读名称')
  assert.match(source, /previousContent/, '必须支持保留旧内容')
  assert.match(source, /focusKey/)
})

test('并发重试只执行一次，完成后才允许下一次', async () => {
  let attempts = 0
  const retry = createSingleFlight(async () => {
    attempts += 1
    await new Promise((done) => setTimeout(done, 5))
    return attempts
  })
  const first = retry()
  const second = retry()
  assert.strictEqual(first, second, '并发重试必须复用同一进行中的操作')
  assert.equal(await first, 1)
  assert.equal(attempts, 1, '同一进行中的请求只执行一次')
  assert.equal(await retry(), 2, '上一次重试完成后才允许下一次重试')
})

test('复位键变化判定只认值变化', () => {
  assert.equal(
    hasResetKeyChanged(['tenant-a', 'user-a'], ['tenant-a', 'user-a']),
    false,
  )
  assert.equal(
    hasResetKeyChanged(['tenant-a', 'user-a'], ['tenant-b', 'user-a']),
    true,
  )
  assert.equal(hasResetKeyChanged(['tenant-a'], ['tenant-a', 'user-a']), true)
})

test('诊断信息同时给出消息、状态码与组件堆栈', () => {
  const diagnostic = diagnosticText(
    Object.assign(new Error('请求失败'), { status: 503 }),
    'at FeatureBoundary (App.tsx:1:1)',
  )
  assert.match(diagnostic, /请求失败/)
  assert.match(diagnostic, /HTTP 状态：503/)
  assert.match(diagnostic, /组件堆栈：/)
  assert.equal(isStreamDisconnected('原型执行连接中断，请重新尝试。'), true)
  assert.equal(isStreamDisconnected('原型执行成功'), false)
})
