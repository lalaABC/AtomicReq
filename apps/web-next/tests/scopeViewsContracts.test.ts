import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import test from 'node:test'
import { parse } from '@babel/parser'

// 两条行为契约没法在 node:test 里真实挂载 React 组件（项目没有 DOM 测试环境），
// 这里按仓库既有契约测试的做法，用 AST 校验状态归属与 props 传递链路。
const appRoot = join(import.meta.dirname, '..')
const scopeViewsPath = 'src/pages/projects/ProjectScopeViews.tsx'
const workspacePath = 'src/pages/projects/ProjectWorkspacePage.tsx'

const readSource = (path: string) => readFile(join(appRoot, path), 'utf8')

type AstNode = {
  type: string
  start?: number | null
  end?: number | null
  [key: string]: unknown
}

function parseTsx(source: string): AstNode {
  return parse(source, {
    sourceType: 'module',
    plugins: ['typescript', 'jsx'],
  }) as unknown as AstNode
}

function findNode(
  node: unknown,
  predicate: (candidate: AstNode) => boolean,
): AstNode | undefined {
  if (Array.isArray(node)) {
    for (const item of node) {
      const hit = findNode(item, predicate)
      if (hit) return hit
    }
    return undefined
  }
  if (!node || typeof node !== 'object') return undefined
  const candidate = node as AstNode
  if (typeof candidate.type !== 'string') return undefined
  if (predicate(candidate)) return candidate
  for (const [key, value] of Object.entries(candidate)) {
    if (key === 'loc' || key === 'start' || key === 'end' || key === 'extra')
      continue
    const hit = findNode(value, predicate)
    if (hit) return hit
  }
  return undefined
}

function findFunction(ast: AstNode, name: string): AstNode {
  const node = findNode(ast, (candidate) => {
    if (candidate.type !== 'FunctionDeclaration') return false
    const id = candidate.id as AstNode | null | undefined
    return id?.type === 'Identifier' && id.name === name
  })
  assert.ok(node, `源码中找不到函数 ${name}`)
  return node
}

function isCallTo(node: AstNode, calleeName: string): boolean {
  if (node.type !== 'CallExpression') return false
  const callee = node.callee as AstNode | undefined
  return callee?.type === 'Identifier' && callee.name === calleeName
}

function jsxName(node: AstNode): string | null {
  const name = node.name as AstNode | undefined
  return name?.type === 'JSXIdentifier' && typeof name.name === 'string'
    ? name.name
    : null
}

function jsxAttribute(node: AstNode, name: string): AstNode | undefined {
  const attributes = node.attributes as AstNode[] | undefined
  return attributes?.find((attribute) => {
    if (attribute.type !== 'JSXAttribute') return false
    const key = attribute.name as AstNode | undefined
    return key?.type === 'JSXIdentifier' && key.name === name
  })
}

function jsxAttributeText(
  source: string,
  node: AstNode,
  name: string,
): string | null {
  const attribute = jsxAttribute(node, name)
  if (!attribute || attribute.start == null || attribute.end == null)
    return null
  return source.slice(attribute.start, attribute.end)
}

function assertAttributeMatches(
  source: string,
  element: AstNode,
  name: string,
  pattern: RegExp,
): void {
  const text = jsxAttributeText(source, element, name)
  assert.ok(text, `JSX 元素缺少 ${name} 属性`)
  assert.match(text, pattern)
}

function findScopeViewsBranch(ast: AstNode, view: string): AstNode | undefined {
  return findNode(ast, (candidate) => {
    if (
      candidate.type !== 'JSXOpeningElement' ||
      jsxName(candidate) !== 'ProjectScopeViews'
    )
      return false
    const value = jsxAttribute(candidate, 'view')?.value as AstNode | undefined
    return value?.type === 'StringLiteral' && value.value === view
  })
}

test('流程/规则草稿状态归顶层 ProjectScopeViews 所有，切视图后不丢', async () => {
  const source = await readSource(scopeViewsPath)
  const ast = parseTsx(source)

  const top = findFunction(ast, 'ProjectScopeViews')
  const topBody = top.body as AstNode
  const hookCall = findNode(topBody, (candidate) =>
    isCallTo(candidate, 'useScopeViewState'),
  )
  assert.ok(hookCall, '顶层 ProjectScopeViews 必须调用 useScopeViewState')

  // 草稿 hook 必须在结构导图/需求文档的视图早退之前执行，否则切视图即卸载丢草稿。
  const statements = topBody.body as AstNode[]
  const viewBranch = statements.find((statement) => {
    if (statement.type !== 'IfStatement') return false
    const text = source.slice(statement.start ?? 0, statement.end ?? 0)
    return text.includes("view === 'mindmap'")
  })
  assert.ok(viewBranch, '缺少结构导图早退分支')
  assert.ok(
    (hookCall.start ?? Number.MAX_SAFE_INTEGER) < (viewBranch.start ?? 0),
    '草稿 hook 必须早于视图早退',
  )

  // 状态只由顶层持有：功能清单子组件不得再调一遍 hook（否则又变成各视图各一份）。
  const features = findFunction(ast, 'ScopeFeaturesView')
  assert.equal(
    findNode(features.body, (candidate) =>
      isCallTo(candidate, 'useScopeViewState'),
    ),
    undefined,
    'ScopeFeaturesView 不能自持草稿状态',
  )
  const featuresParam = (features.params as AstNode[])[0]
  assert.equal(featuresParam.type, 'ObjectPattern')
  const receivesViewState = (featuresParam.properties as AstNode[]).some(
    (property) =>
      property.type === 'ObjectProperty' &&
      (property.key as AstNode | undefined)?.name === 'viewState',
  )
  assert.ok(
    receivesViewState,
    'ScopeFeaturesView 必须通过 props 接收 viewState',
  )

  const featuresElement = findNode(topBody, (candidate) =>
    candidate.type === 'JSXOpeningElement'
      ? jsxName(candidate) === 'ScopeFeaturesView'
      : false,
  )
  assert.ok(featuresElement, '顶层必须渲染 ScopeFeaturesView')
  assert.ok(
    jsxAttribute(featuresElement, 'viewState'),
    '渲染 ScopeFeaturesView 时必须传入 viewState',
  )
})

test('需求文档视图恢复「已提报至资产入库待审」提示条', async () => {
  const pageSource = await readSource(workspacePath)
  const pageAst = parseTsx(pageSource)

  // 工作台 doc 分支与功能清单分支一样，把提报回执交给画布。
  const docBranch = findScopeViewsBranch(pageAst, 'doc')
  assert.ok(docBranch, '工作台缺少 view="doc" 分支')
  assertAttributeMatches(
    pageSource,
    docBranch,
    'promoteSuccessName',
    /requirements\.promoteSuccessName/,
  )
  assertAttributeMatches(
    pageSource,
    docBranch,
    'onDismissPromote',
    /requirements\.dismissPromoteSuccess\(\)/,
  )
  const scopeBranch = findScopeViewsBranch(pageAst, 'scope')
  assert.ok(scopeBranch, '工作台缺少 view="scope" 分支')
  assertAttributeMatches(
    pageSource,
    scopeBranch,
    'promoteSuccessName',
    /requirements\.promoteSuccessName/,
  )
  assertAttributeMatches(
    pageSource,
    scopeBranch,
    'onDismissPromote',
    /requirements\.dismissPromoteSuccess\(\)/,
  )

  // 顶层 ProjectScopeViews 直接通过 Toast 消费 promoteSuccessName 与 onDismissPromote，
  // 保证功能清单、结构导图、需求文档三个子视图都统一弹出「已提报至资产入库待审」回执。
  const scopeSource = await readSource(scopeViewsPath)
  const scopeAst = parseTsx(scopeSource)
  const top = findFunction(scopeAst, 'ProjectScopeViews')
  const topSource = scopeSource.slice(top.start ?? 0, top.end ?? 0)
  assert.ok(
    topSource.includes('useToast()'),
    '顶层 ProjectScopeViews 应启用 useToast',
  )
  assert.ok(topSource.includes('已提报至资产入库待审'))
  assert.ok(topSource.includes('查看入库待审'))
  assert.ok(topSource.includes('onDismissPromote'))
})

test('需求文档用 Markdown 正文、同源目录锚点和工作台内滚动', async () => {
  const documentSource = await readSource(
    'src/pages/projects/scope/ScopeDocumentView.tsx',
  )
  const documentAst = parseTsx(documentSource)
  const documentView = findFunction(documentAst, 'ScopeDocumentView')

  assert.ok(
    findNode(documentView.body, (candidate) =>
      candidate.type === 'JSXOpeningElement'
        ? jsxName(candidate) === 'Markdown'
        : false,
    ),
    '文档正文必须使用 Astryx Markdown 组件渲染',
  )
  assert.ok(documentSource.includes('createMarkdownHeadingLinks'))
  assert.match(documentSource, /plugins:\s*markdownPlugins/)
  assert.ok(documentSource.includes('scopeTableLayout'))
  assert.ok(
    documentSource.includes(
      'components={{ heading: DocumentMarkdownHeading }}',
    ),
  )
  assert.ok(
    documentSource.includes(
      "heading.scrollIntoView({ behavior: 'smooth', block: 'start' })",
    ),
    '目录应滚动正文容器中的标题，避免写入项目路由 hash',
  )

  const scopeSource = await readSource(scopeViewsPath)
  assert.match(scopeSource, /const documentScrollRef = useRef/)
  assert.match(scopeSource, /ref=\{documentScrollRef\}/)
  assert.match(scopeSource, /scrollContainerRef=\{documentScrollRef\}/)
})
