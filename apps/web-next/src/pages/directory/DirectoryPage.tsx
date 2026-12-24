import { Heading, Layout, LayoutContent, VStack } from '@astryxdesign/core'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { useMemo, useState } from 'react'
import type { UserInfo } from '../../api/client'
import { canManageRbac, canViewAudit } from '../../auth/permissions'
import type { DirectorySection } from '../../shell/router'
import { AgentHubPanel } from './AgentHubPanel'
import { AuditLogPanel } from './AuditLogPanel'
import { DepartmentManagementPanel } from './DepartmentManagementPanel'
import { DocTemplatesPanel } from './DocTemplatesPanel'
import { MemberDirectoryPanel } from './MemberDirectoryPanel'
import { RbacRolesPanel } from './RbacRolesPanel'

type AccessTab = 'members' | 'departments' | 'roles' | 'audit'

export function DirectoryPage({
  section,
  user,
}: {
  section: DirectorySection
  user: UserInfo
}) {
  const allowRbac = canManageRbac(user)
  const allowAudit = canViewAudit(user)

  const accessTabs = useMemo(() => {
    const items: Array<{ value: AccessTab; label: string }> = []
    if (allowRbac) {
      items.push({ value: 'members', label: '成员管理' })
      items.push({ value: 'departments', label: '部门管理' })
      items.push({ value: 'roles', label: '角色权限' })
    }
    if (allowAudit) {
      items.push({ value: 'audit', label: '审计日志' })
    }
    return items
  }, [allowAudit, allowRbac])

  const [tabChoice, setTabChoice] = useState<AccessTab>(
    allowRbac ? 'members' : 'audit',
  )
  const activeTab: AccessTab = accessTabs.some((t) => t.value === tabChoice)
    ? tabChoice
    : (accessTabs[0]?.value ?? 'members')

  if (section === 'ai') {
    return (
      <Layout height="fill" contentWidth={1280} padding={4}>
        <LayoutContent>
          <VStack gap={4}>
            <Heading level={2}>智能体中心</Heading>
            <AgentHubPanel />
          </VStack>
        </LayoutContent>
      </Layout>
    )
  }

  if (section === 'templates') {
    return (
      <Layout height="fill" contentWidth={1280} padding={4}>
        <LayoutContent>
          <VStack gap={4}>
            <Heading level={2}>文档模板</Heading>
            <DocTemplatesPanel isAdmin={user.role === 'admin'} />
          </VStack>
        </LayoutContent>
      </Layout>
    )
  }

  return (
    <Layout height="fill" contentWidth={1280} padding={4}>
      <LayoutContent>
        <VStack gap={4}>
          <Heading level={2}>成员与权限</Heading>

          {accessTabs.length > 1 && (
            <TabList
              value={activeTab}
              onChange={(value) => setTabChoice(value as AccessTab)}
              size="sm"
              isFullBleed
            >
              {accessTabs.map((tab) => (
                <Tab key={tab.value} value={tab.value} label={tab.label} />
              ))}
            </TabList>
          )}

          {activeTab === 'members' && allowRbac ? (
            <MemberDirectoryPanel
              user={user}
              onManageDepartments={() => setTabChoice('departments')}
            />
          ) : activeTab === 'departments' && allowRbac ? (
            <DepartmentManagementPanel />
          ) : activeTab === 'roles' && allowRbac ? (
            <RbacRolesPanel />
          ) : (
            <AuditLogPanel />
          )}
        </VStack>
      </LayoutContent>
    </Layout>
  )
}
