import { collectScopeFeatures, type ScopeNode } from '../scopeTreeModel'

/** 端、模块、页面、后端能力节点默认可展开，功能行本身是叶子。 */
export function collectGroupIds(nodes: readonly ScopeNode[]): string[] {
  return nodes.flatMap((node) => [
    ...(node.kind === 'feature' ? [] : [node.id]),
    ...collectGroupIds(node.children ?? []),
  ])
}

export function summarize(nodes: readonly ScopeNode[]): {
  pages: number
  features: number
  confirmed: number
  confirmedHours: number
  drafts: number
  backend: number
  hours: number
} {
  const rows = collectScopeFeatures(nodes)
  const confirmedRows = rows.filter((row) => row.status === 'confirmed')
  return {
    pages: nodes.reduce((sum, node) => sum + node.pageCount, 0),
    features: rows.length,
    confirmed: confirmedRows.length,
    confirmedHours: confirmedRows.reduce((sum, row) => sum + row.hours, 0),
    drafts: rows.filter((row) => row.status === 'draft').length,
    backend: rows.filter((row) => row.layer === 'backend').length,
    hours: nodes.reduce((sum, node) => sum + node.hours, 0),
  }
}

export type ScopeTreeSummary = ReturnType<typeof summarize>
