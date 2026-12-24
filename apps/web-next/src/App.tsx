import { Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState } from 'react'
import {
  ApiError,
  clearToken,
  getProject,
  getToken,
  listProjects,
  me,
  pendingCandidateReviews,
  type UserInfo,
} from './api/client'
import { projectKey } from './api/queryKeys'
import {
  canApproveProjectReview,
  canCreateProject,
  canManageAiHub,
  canManageRbac,
  canReviewPromotions,
  canViewAssets,
  canViewAudit,
} from './auth/permissions'
import { ModulesPage } from './pages/assets/ModulesPage'
import { SolutionsPage } from './pages/assets/SolutionsPage'
import { AtomLibraryPage } from './pages/atoms/AtomLibraryPage'
import { CandidateReviewPage } from './pages/candidates/CandidateReviewPage'
import { DirectoryPage } from './pages/directory/DirectoryPage'
import { HomePage } from './pages/home/HomePage'
import { LoginPage } from './pages/login/LoginPage'
import { ProjectsPage } from './pages/projects/ProjectsPage'
import { ProjectWorkspacePage } from './pages/projects/ProjectWorkspacePage'
import { RulesFlowsPage } from './pages/rules/RulesFlowsPage'
import { ErrorBoundary } from './shared/errors/ErrorBoundary'
import { AppShellLayout } from './shell/AppShellLayout'
import {
  allProjectsHref,
  directories,
  projectHref,
  projectsHref,
  useRoute,
  WORKSPACE_TAB_LABELS,
} from './shell/router'

function Console({ user, onLogout }: { user: UserInfo; onLogout: () => void }) {
  const route = useRoute()
  const queryClient = useQueryClient()
  const projectId = route.name === 'project' ? route.projectId : ''
  const project = useQuery({
    queryKey: projectKey(projectId),
    queryFn: () => getProject(projectId),
    enabled: Boolean(projectId),
  })
  const projects = useQuery({
    queryKey: ['shell-active-project'],
    queryFn: () => listProjects({ limit: 1, offset: 0 }),
  })
  const allowAssets = canViewAssets(user)
  const allowPromotions = canReviewPromotions(user)
  const allowReviewProjects = canApproveProjectReview(user)
  const allowCreate = canCreateProject(user)
  const allowRbac = canManageRbac(user)
  const allowAiHub = canManageAiHub(user)
  const allowAudit = canViewAudit(user)
  // 与首页、待审工作台共用同一队列缓存，写入后徽标同步刷新。
  const candidates = useQuery({
    ...pendingCandidateReviews(user.id),
    enabled: allowPromotions,
  })
  const pendingReviewCount =
    (projects.data?.counts?.review ?? 0) +
    (projects.data?.counts?.pending_review ?? 0)
  useEffect(() => {
    if (!window.location.hash)
      window.history.replaceState(null, '', projectsHref())
  }, [])

  const current = project.data
  useEffect(() => {
    if (route.name !== 'project' || !current || current.id === projectId) return
    queryClient.setQueryData(projectKey(current.id), current)
    window.history.replaceState(null, '', projectHref(current.id, route.tab))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  }, [current, projectId, route, queryClient])
  let title = '首页'
  let parent = '工作空间'
  let page: ReactNode
  const forbidden = (
    <VStack padding={5}>
      <Banner
        status="warning"
        title="当前账号无权访问此页面"
        description="如需开通对应权限，请联系系统管理员在「成员与权限」中调整角色配置。"
      />
    </VStack>
  )
  switch (route.name) {
    case 'projectsAll':
      title = '全部项目'
      page = (
        <ProjectsPage
          key={`${route.query ?? ''}:${route.stage ?? ''}`}
          initialQuery={route.query}
          initialStage={route.stage}
          canCreate={allowCreate}
          user={user}
        />
      )
      break
    case 'reviews':
      parent = '待我处理'
      title = '项目待审'
      page = allowReviewProjects ? (
        <ProjectsPage
          key="review-queue"
          initialStage="review"
          reviewQueueMode
          canCreate={false}
          user={user}
        />
      ) : (
        forbidden
      )
      break
    case 'project':
      title = current
        ? `${current.code} · ${WORKSPACE_TAB_LABELS[route.tab]}`
        : '项目工作台'
      page = (
        <ProjectWorkspacePage
          key={projectId}
          projectId={projectId}
          tab={route.tab}
          user={user}
        />
      )
      break
    case 'solutions':
      parent = '标准资产库'
      title = '行业方案库'
      page = allowAssets ? <SolutionsPage /> : forbidden
      break
    case 'modules':
      parent = '标准资产库'
      title = '功能模块库'
      page = allowAssets ? <ModulesPage /> : forbidden
      break
    case 'candidates':
      parent = '待我处理'
      title = '入库待审'
      page = allowPromotions ? (
        <CandidateReviewPage userId={user.id} />
      ) : (
        forbidden
      )
      break
    case 'atoms':
      parent = '标准资产库'
      title = '标准功能库'
      page = allowAssets ? <AtomLibraryPage /> : forbidden
      break
    case 'rules':
      parent = '标准资产库'
      title = '规则与流程库'
      page = allowAssets ? <RulesFlowsPage /> : forbidden
      break
    case 'directory': {
      const isUsers = route.section === 'users'
      const isAi = route.section === 'ai'
      const isTemplates = route.section === 'templates'
      const allowed = isUsers
        ? allowRbac || allowAudit
        : isAi
          ? allowAiHub
          : isTemplates
            ? true
            : allowAssets
      parent = isUsers || isAi || isTemplates ? '系统管理' : '标准资产库'
      title = directories[route.section]
      page = allowed ? (
        <DirectoryPage
          key={route.section}
          section={route.section}
          user={user}
        />
      ) : (
        forbidden
      )
      break
    }
    default:
      page = <HomePage key="home" user={user} />
  }
  // 路由/账号上下文变化即复位，避免上一处渲染错误残留在新页面上。
  const featureResetKeys = [
    user.tenant_id,
    user.id,
    route.name,
    route.name === 'project' ? route.projectId : '',
    route.name === 'project' ? route.tab : '',
    route.name === 'directory' ? route.section : '',
  ]
  const safeHref = route.name === 'project' ? allProjectsHref() : projectsHref()
  // 项目工作台是沉浸式壳层：不套外层 TopNav / SideNav，自己管顶栏与双栏。
  if (route.name === 'project')
    return (
      <ErrorBoundary
        scope="feature"
        resetKeys={featureResetKeys}
        safeHref={safeHref}
        safeLabel="返回安全入口"
      >
        {page}
      </ErrorBoundary>
    )
  return (
    <AppShellLayout
      user={user}
      onLogout={onLogout}
      activeNav={route.name === 'directory' ? route.section : route.name}
      activeProject={projects.data?.items[0]}
      projectContext={null}
      projectCount={projects.data?.total}
      pendingReviewCount={allowReviewProjects ? pendingReviewCount : undefined}
      pendingCandidateCount={
        allowPromotions ? candidates.data?.total : undefined
      }
      breadcrumb={{ parent, current: title }}
    >
      <ErrorBoundary
        scope="feature"
        resetKeys={featureResetKeys}
        safeHref={safeHref}
        safeLabel="返回安全入口"
      >
        {page}
      </ErrorBoundary>
    </AppShellLayout>
  )
}

export default function App() {
  const [token, setSessionToken] = useState(getToken)
  const cache = useQueryClient()
  useEffect(() => {
    const sync = () => {
      if (token !== getToken()) {
        cache.clear()
        setSessionToken(getToken())
      }
    }
    window.addEventListener('storage', sync)
    window.addEventListener('atomicreq:logout', sync)
    return () => {
      window.removeEventListener('storage', sync)
      window.removeEventListener('atomicreq:logout', sync)
    }
  }, [cache, token])
  const session = useQuery({
    queryKey: ['session'],
    queryFn: me,
    enabled: Boolean(token),
    retry: false,
    staleTime: 0,
  })
  const logout = () => {
    clearToken()
    cache.clear()
    setSessionToken(null)
  }
  if (
    !token ||
    (session.error instanceof ApiError && session.error.status === 401)
  )
    return (
      <LoginPage
        onLoggedIn={() => {
          cache.clear()
          setSessionToken(getToken())
        }}
      />
    )
  if (session.isError)
    return (
      <Banner
        status="error"
        title="登录状态校验失败"
        description={session.error.message}
        endContent={
          <button type="button" onClick={() => void session.refetch()}>
            重试
          </button>
        }
      />
    )
  if (!session.data)
    return (
      <VStack padding={10}>
        <Text type="supporting">正在校验登录状态…</Text>
      </VStack>
    )
  return <Console key={session.data.id} user={session.data} onLogout={logout} />
}
