import { Button, HStack, Icon, Spinner, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Link } from '@astryxdesign/core/Link'
import { ArrowLeftIcon } from '@heroicons/react/24/outline'
import { useQuery } from '@tanstack/react-query'
import { ApiError, getProject, type UserInfo } from '../../api/client'
import { projectKey } from '../../api/queryKeys'
import { allProjectsHref, type WorkspaceTab } from '../../shell/router'
import { WorkspaceBody } from './WorkspaceBody'

type Props = {
  user: UserInfo
  projectId: string
  tab: WorkspaceTab
}

export function ProjectWorkspacePage({ projectId, tab, user }: Props) {
  const projectQuery = useQuery({
    queryKey: projectKey(projectId),
    queryFn: () => getProject(projectId),
  })

  if (projectQuery.isPending) {
    return (
      <VStack gap={0} height="100%">
        <HStack hAlign="center" padding={10}>
          <Spinner label="正在打开项目工作台…" />
        </HStack>
      </VStack>
    )
  }
  if (projectQuery.isError) {
    const notFound =
      projectQuery.error instanceof ApiError &&
      projectQuery.error.status === 404
    return (
      <VStack gap={3} padding={6}>
        <Link href={allProjectsHref()} isStandalone>
          <HStack gap={1} vAlign="center">
            <Icon icon={ArrowLeftIcon} size="sm" />
            全部项目
          </HStack>
        </Link>
        {notFound ? (
          <Banner
            status="warning"
            title="项目不存在或无权访问"
            description="请返回全部项目重新选择。"
          />
        ) : (
          <Banner
            status="error"
            title="项目读取失败"
            description={
              projectQuery.error instanceof Error
                ? projectQuery.error.message
                : '请稍后重试'
            }
            endContent={
              <Button
                label="重新加载"
                variant="secondary"
                size="sm"
                onClick={() => void projectQuery.refetch()}
              />
            }
          />
        )}
      </VStack>
    )
  }

  return (
    <WorkspaceBody
      key={projectId}
      project={projectQuery.data}
      projectId={projectId}
      tab={tab}
      user={user}
    />
  )
}
