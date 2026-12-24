import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

function readSrc(relativePath: string): string {
  return readFileSync(
    new URL(`../src/${relativePath}`, import.meta.url),
    'utf8',
  )
}

test('全部项目与标准功能库采用一致的 Layout 留白与 Card 包裹表格，并开放列宽拖拽', () => {
  const projectsPage = readSrc('pages/projects/ProjectsPage.tsx')
  const projectCols = readSrc('pages/projects/projectsPageColumns.tsx')
  const atomPage = readSrc('pages/atoms/AtomLibraryPage.tsx')
  const atomCols = readSrc('pages/atoms/atomLibraryColumns.tsx')
  const auditPanel = readSrc('pages/directory/AuditLogPanel.tsx')

  assert.doesNotMatch(projectsPage, /contentWidth=\{1320\}/)
  assert.match(projectsPage, /<LayoutHeader hasDivider padding=\{4\}>/)
  assert.match(projectsPage, /<LayoutContent padding=\{4\}>/)
  assert.match(projectsPage, /<Card padding=\{0\}>\s*<Table/)
  assert.match(projectsPage, /useTableResize\(/)
  assert.match(projectsPage, /plugins=\{\{\s*columnResize\s*\}\}/)
  assert.match(projectCols, /label="工作台"/)

  assert.match(atomPage, /<LayoutHeader hasDivider padding=\{4\}>/)
  assert.match(atomPage, /<LayoutContent padding=\{4\}>/)
  assert.match(atomPage, /<Card padding=\{0\}>\s*<Table<SearchHit>/)
  assert.match(atomPage, /plugins=\{\{\s*columnResize\s*\}\}/)
  assert.match(atomCols, /width:\s*pixel\(96\)/)

  assert.match(auditPanel, /<Card padding=\{0\}>\s*<Table/)
  assert.match(auditPanel, /plugins=\{\{\s*columnResize\s*\}\}/)
})

test('全站标准列表页统一接入 useTableResize 可调列宽', () => {
  const files = [
    'pages/home/RecentProjectsSection.tsx',
    'pages/candidates/CandidateReviewPage/HistoryTab.tsx',
    'pages/directory/MemberDirectoryPanel.tsx',
    'pages/directory/DepartmentManagementPanel.tsx',
    'pages/directory/RbacRolesPanel.tsx',
    'pages/directory/AgentHubModelsTab.tsx',
  ]
  for (const file of files) {
    const content = readSrc(file)
    assert.match(content, /useTableResize\(/, `${file} 缺少 useTableResize`)
    assert.match(
      content,
      /plugins=\{\{\s*columnResize\s*\}\}/,
      `${file} 缺少 columnResize 插件绑定`,
    )
  }
})
