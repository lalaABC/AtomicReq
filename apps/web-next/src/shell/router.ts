import { useEffect, useState } from 'react'

export const WORKSPACE_TABS = [
  'scope',
  'mindmap',
  'doc',
  'proto',
  'artifacts',
  'review',
] as const

export type WorkspaceTab = (typeof WORKSPACE_TABS)[number]

export const WORKSPACE_TAB_LABELS: Record<WorkspaceTab, string> = {
  scope: '功能清单',
  mindmap: '结构导图',
  doc: '需求文档',
  proto: '页面原型',
  artifacts: '产物目录',
  review: '定稿与管理',
}

/** 对客演示只保留客户可见的标签：「产物目录」「定稿与管理」属于内部流程。 */
export function visibleWorkspaceTabs(
  demoMode: boolean,
): readonly WorkspaceTab[] {
  return demoMode
    ? WORKSPACE_TABS.filter((tab) => tab !== 'artifacts' && tab !== 'review')
    : WORKSPACE_TABS
}

/** 演示态停在已隐藏的内部标签时，画布回落到功能清单。 */
export function effectiveWorkspaceTab(
  tab: WorkspaceTab,
  demoMode: boolean,
): WorkspaceTab {
  const hidden: readonly WorkspaceTab[] = ['artifacts', 'review']
  return demoMode && hidden.includes(tab) ? 'scope' : tab
}

export type Route =
  | { name: 'projects' }
  | { name: 'projectsAll'; query?: string; stage?: string }
  | { name: 'reviews' }
  | { name: 'solutions' }
  | { name: 'modules' }
  | { name: 'atoms' }
  | { name: 'rules' }
  | { name: 'candidates' }
  | { name: 'directory'; section: DirectorySection }
  | { name: 'project'; projectId: string; tab: WorkspaceTab }

export const directories = {
  industries: '行业方案库',
  modules: '功能模块库',
  users: '成员与权限',
  ai: '智能体中心',
  templates: '文档模板',
} as const

export type DirectorySection = keyof typeof directories

export function directoryHref(section: DirectorySection) {
  return `#/${section === 'users' || section === 'ai' || section === 'templates' ? 'settings' : 'assets'}/${section}`
}

export function isWorkspaceTab(
  value: string | null | undefined,
): value is WorkspaceTab {
  return (
    Boolean(value) &&
    (WORKSPACE_TABS as readonly string[]).includes(value as string)
  )
}

function decodeProjectId(value: string): string {
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

export function parseRoute(hash: string): Route {
  const raw = hash.replace(/^#/, '')
  const queryIndex = raw.indexOf('?')
  const pathPart = queryIndex === -1 ? raw : raw.slice(0, queryIndex)
  const queryPart = queryIndex === -1 ? '' : raw.slice(queryIndex + 1)
  const segments = pathPart.split('/').filter(Boolean)
  const search = new URLSearchParams(queryPart)

  if (pathPart === '/reviews') {
    return { name: 'reviews' }
  }
  if (
    pathPart === '/projects/all' ||
    (pathPart === '/projects' && search.has('q'))
  ) {
    const q = search.get('q')?.trim()
    const stage = search.get('stage')?.trim() || undefined
    return {
      name: 'projectsAll',
      ...(q ? { query: q } : {}),
      ...(stage ? { stage } : {}),
    }
  }
  if (
    segments[0] === 'solutions' ||
    pathPart === '/assets/solutions' ||
    pathPart === '/assets/industries'
  )
    return { name: 'solutions' }
  if (segments[0] === 'modules' || pathPart === '/assets/modules')
    return { name: 'modules' }
  if (segments[0] === 'atoms' || pathPart === '/assets/atoms')
    return { name: 'atoms' }
  if (segments[0] === 'rules' || pathPart === '/assets/rules')
    return { name: 'rules' }
  if (segments[0] === 'candidates' || pathPart === '/assets/promotions')
    return { name: 'candidates' }
  const section = segments[1] as DirectorySection
  if (
    Object.hasOwn(directories, section) &&
    directoryHref(section) === `#${pathPart}`
  )
    return { name: 'directory', section }
  if (['project', 'projects'].includes(segments[0]) && segments[1]) {
    const tab = search.get('tab')
    return {
      name: 'project',
      projectId: decodeProjectId(segments[1]),
      tab: isWorkspaceTab(tab) ? tab : 'scope',
    }
  }
  return { name: 'projects' }
}

export function projectsHref(): string {
  return '#/home'
}

export function allProjectsHref(query?: string, stage?: string): string {
  const params = new URLSearchParams()
  const trimmed = query?.trim()
  if (trimmed) params.set('q', trimmed)
  if (stage) params.set('stage', stage)
  const qs = params.toString()
  return qs ? `#/projects/all?${qs}` : '#/projects/all'
}

export function reviewQueueHref(): string {
  return '#/reviews'
}

export function solutionsHref(): string {
  return '#/assets/solutions'
}

export function modulesHref(): string {
  return '#/assets/modules'
}

export function atomsHref(): string {
  return '#/atoms'
}

export function rulesHref(): string {
  return '#/assets/rules'
}

export function candidatesHref(): string {
  return '#/candidates'
}

export function projectHref(
  projectId: string,
  tab: WorkspaceTab = 'scope',
): string {
  return `#/projects/${encodeURIComponent(projectId)}?tab=${tab}`
}

export function navigate(href: string): void {
  if (window.location.hash === href) return
  window.location.hash = href
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() =>
    parseRoute(window.location.hash),
  )
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
