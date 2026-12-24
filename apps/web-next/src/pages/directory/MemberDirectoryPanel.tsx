import {
  Button,
  Card,
  Divider,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  StackItem,
  Table,
  Text,
  TextInput,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Switch } from '@astryxdesign/core/Switch'
import { MagnifyingGlassIcon, PlusIcon } from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import { request, type UserInfo } from '../../api/client'
import { dataScopeLabel, mergeMaxDataScope } from '../../api/governance'
import { GovernanceApiError } from '../../api/governanceClient'
import {
  getUserRoles,
  listDepartments,
  listRbacRoles,
  type RbacRole,
  updateUserRoles,
} from '../../api/governanceRbac'
import { ListRow, ListRows, useTableResize } from '../../shared/ui'
import {
  buildMemberColumns,
  type DirectoryMember as Member,
} from './memberColumns'

type StatusFilter = 'all' | 'active' | 'inactive'

function ResetPasswordDialog({
  member,
  onClose,
}: {
  member: Member | null
  onClose: () => void
}) {
  const [password, setPassword] = useState('')
  const [done, setDone] = useState<string | null>(null)

  const handleClose = () => {
    setPassword('')
    setDone(null)
    reset.reset()
    onClose()
  }

  const reset = useMutation({
    mutationFn: async () => {
      if (!member) return
      await request(
        `/auth/users/${encodeURIComponent(member.id)}/reset-password`,
        {
          method: 'POST',
          body: JSON.stringify({ new_password: password }),
        },
      )
    },
    onSuccess: () => {
      setDone(
        `已重置「${member?.display_name ?? ''}」的登录密码，旧会话已失效。`,
      )
      setPassword('')
    },
  })

  return (
    <Dialog
      isOpen={Boolean(member)}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      purpose="form"
      width="min(28rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title={`重置密码 · ${member?.display_name ?? ''}`}
          onOpenChange={(open) => {
            if (!open) handleClose()
          }}
        />
        <VStack gap={3} padding={4}>
          <TextInput
            label="新密码（至少 8 位）"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(value) => {
              setDone(null)
              setPassword(value)
            }}
            width="100%"
          />
          {reset.isError && (
            <Banner
              status="error"
              title="密码重置失败"
              description={reset.error.message}
            />
          )}
          {done && (
            <Banner status="success" title="重置成功" description={done} />
          )}
          <HStack gap={2} hAlign="end">
            <Button
              variant="secondary"
              label={done ? '关闭' : '取消'}
              onClick={handleClose}
            />
            <Button
              label={reset.isPending ? '提交中…' : '确认重置'}
              variant="primary"
              isDisabled={
                reset.isPending || password.length < 8 || Boolean(done)
              }
              onClick={() => reset.mutate()}
            />
          </HStack>
        </VStack>
      </VStack>
    </Dialog>
  )
}

function MemberEditorDrawer({
  isOpen,
  editingMember,
  currentUserId,
  roles,
  departments,
  onManageDepartments,
  onClose,
}: {
  isOpen: boolean
  editingMember: Member | null
  currentUserId: string
  roles: RbacRole[]
  departments: string[]
  onManageDepartments?: () => void
  onClose: () => void
}) {
  const cache = useQueryClient()
  const isEdit = Boolean(editingMember)
  const isSelf = editingMember?.id === currentUserId

  const assignmentQuery = useQuery({
    queryKey: ['governance', 'rbac', 'user-roles', editingMember?.id],
    queryFn: () => getUserRoles(editingMember ? editingMember.id : ''),
    enabled: Boolean(isOpen && editingMember),
  })

  const [displayName, setDisplayName] = useState(
    editingMember?.display_name ?? '',
  )
  const [email, setEmail] = useState(editingMember?.email ?? '')
  const [password, setPassword] = useState('')
  const [department, setDepartment] = useState(editingMember?.department ?? '')
  const [isActive, setIsActive] = useState(editingMember?.is_active ?? true)
  const [draftRoleIds, setDraftRoleIds] = useState<string[] | null>(() => {
    if (editingMember) return null
    const defaultRole = roles.find((r) => r.code === 'bd') ?? roles[0] ?? null
    return defaultRole ? [defaultRole.id] : []
  })
  const [error, setError] = useState<string | null>(null)

  const selectedRoleIds = useMemo(() => {
    if (draftRoleIds !== null) return draftRoleIds
    if (assignmentQuery.data?.role_ids?.length) {
      return assignmentQuery.data.role_ids
    }
    if (editingMember?.role_ids?.length) {
      return editingMember.role_ids
    }
    const fallback = roles.find((r) => r.code === editingMember?.role)
    return fallback ? [fallback.id] : []
  }, [assignmentQuery.data?.role_ids, draftRoleIds, editingMember, roles])

  const selectedSet = useMemo(() => new Set(selectedRoleIds), [selectedRoleIds])
  const selectedRoles = useMemo(
    () => roles.filter((r) => selectedSet.has(r.id)),
    [roles, selectedSet],
  )
  const effectiveScope = useMemo(
    () => mergeMaxDataScope(selectedRoles.map((r) => r.data_scope)),
    [selectedRoles],
  )
  const effectivePermCount = useMemo(
    () => new Set(selectedRoles.flatMap((r) => r.permissions)).size,
    [selectedRoles],
  )
  const needsDeptWarning = effectiveScope === 'department' && !department.trim()

  const toggleRole = (roleId: string, checked: boolean) => {
    setError(null)
    const next = new Set(selectedRoleIds)
    if (checked) {
      next.add(roleId)
    } else {
      next.delete(roleId)
    }
    setDraftRoleIds(Array.from(next))
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const trimmedName = displayName.trim()
      if (!trimmedName) throw new Error('请填写成员姓名')
      if (selectedRoleIds.length === 0) {
        throw new Error('请至少为成员选择一个角色')
      }
      if (!isEdit) {
        if (!email.trim()) throw new Error('请填写登录邮箱')
        if (password.length < 8) throw new Error('初始密码至少 8 位')
        const primaryCode = selectedRoles[0]?.code ?? 'bd'
        await request('/auth/users', {
          method: 'POST',
          body: JSON.stringify({
            display_name: trimmedName,
            email: email.trim(),
            password,
            department: department.trim() || null,
            role: primaryCode,
            role_ids: selectedRoleIds,
          }),
        })
      } else if (editingMember) {
        await request(`/auth/users/${encodeURIComponent(editingMember.id)}`, {
          method: 'PATCH',
          body: JSON.stringify({
            display_name: trimmedName,
            department: department.trim(),
            ...(isSelf || editingMember.is_superuser
              ? {}
              : { is_active: isActive }),
          }),
        })
        await updateUserRoles(editingMember.id, selectedRoleIds)
      }
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['directory', 'users'] }),
        cache.invalidateQueries({ queryKey: ['governance', 'rbac', 'roles'] }),
        cache.invalidateQueries({
          queryKey: ['governance', 'rbac', 'departments'],
        }),
        ...(editingMember
          ? [
              cache.invalidateQueries({
                queryKey: [
                  'governance',
                  'rbac',
                  'user-roles',
                  editingMember.id,
                ],
              }),
            ]
          : []),
      ])
      onClose()
    },
    onError: (err) => {
      if (
        err instanceof GovernanceApiError &&
        (err.status === 409 || err.code === 'LAST_ADMIN_PROTECTED')
      ) {
        setError(err.message)
        return
      }
      setError(err instanceof Error ? err.message : '保存失败，请重试')
    },
  })

  return (
    <Drawer
      isOpen={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      label={isEdit ? '编辑成员与角色' : '新增成员'}
      width={560}
    >
      <Layout
        header={
          <DrawerHeader
            title={
              isEdit ? `编辑成员 · ${editingMember?.display_name}` : '新增成员'
            }
            onOpenChange={(open) => {
              if (!open) onClose()
            }}
          />
        }
        content={
          <LayoutContent padding={4}>
            <VStack gap={4}>
              {error && (
                <Banner status="error" title="无法保存" description={error} />
              )}

              <VStack gap={3}>
                <Text type="body" weight="semibold">
                  基础信息
                </Text>
                <TextInput
                  label="姓名"
                  value={displayName}
                  onChange={setDisplayName}
                  placeholder="例如：张明"
                  width="100%"
                />
                <TextInput
                  label="登录邮箱"
                  type="email"
                  value={email}
                  onChange={setEmail}
                  placeholder="例如：zhangming@company.com"
                  isReadOnly={isEdit}
                  width="100%"
                />
                {!isEdit && (
                  <TextInput
                    label="初始密码（至少 8 位）"
                    type="password"
                    autoComplete="new-password"
                    value={password}
                    onChange={setPassword}
                    width="100%"
                  />
                )}
                <VStack gap={2}>
                  <Selector
                    label="所属部门"
                    value={department}
                    onChange={(val) => {
                      setError(null)
                      setDepartment(val)
                    }}
                    options={[
                      { value: '', label: '未分配部门' },
                      ...departments.map((dept) => ({
                        value: dept,
                        label: dept,
                      })),
                    ]}
                  />
                  {onManageDepartments && (
                    <HStack hAlign="between" vAlign="center" gap={2}>
                      <Text type="supporting">
                        {departments.length === 0
                          ? '暂无可选部门，请先创建部门'
                          : '部门由管理员在「部门管理」中统一维护'}
                      </Text>
                      <Button
                        size="sm"
                        variant="ghost"
                        label="去部门管理"
                        onClick={() => {
                          onClose()
                          onManageDepartments()
                        }}
                      />
                    </HStack>
                  )}
                </VStack>
                {isEdit && !isSelf && !editingMember?.is_superuser && (
                  <Switch
                    label="账号启用状态"
                    description="停用后该成员将无法登录系统"
                    value={isActive}
                    onChange={setIsActive}
                  />
                )}
              </VStack>

              <Divider />

              <VStack gap={3}>
                <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                  <Text type="body" weight="semibold">
                    分配角色
                  </Text>
                  <Text type="supporting" hasTabularNumbers>
                    已选 {selectedRoles.length} 个 · 范围：
                    {dataScopeLabel(effectiveScope)} · 权限 {effectivePermCount}{' '}
                    项
                  </Text>
                </HStack>

                {needsDeptWarning && (
                  <Banner
                    status="warning"
                    title="建议填写所属部门"
                    description="当前所选角色按「本部门」隔离数据，不填部门将无法查看或审核本部门项目。"
                  />
                )}

                {isEdit && assignmentQuery.isPending ? (
                  <HStack hAlign="center" padding={4}>
                    <Spinner label="读取成员角色…" />
                  </HStack>
                ) : (
                  <ListRows>
                    {roles.map((role) => (
                      <ListRow key={role.id} gap={1}>
                        <HStack
                          hAlign="between"
                          vAlign="center"
                          gap={2}
                          wrap="wrap"
                        >
                          <StackItem size="fill" style={{ minWidth: 0 }}>
                            <CheckboxInput
                              label={role.name}
                              description={
                                role.description ||
                                `含 ${role.permissions.length} 项权限`
                              }
                              value={selectedSet.has(role.id)}
                              onChange={(checked) =>
                                toggleRole(role.id, checked)
                              }
                            />
                          </StackItem>
                          <HStack gap={1} vAlign="center">
                            <Token
                              size="sm"
                              label={dataScopeLabel(role.data_scope)}
                            />
                            <Text type="supporting" hasTabularNumbers>
                              {role.permissions.length} 项
                            </Text>
                          </HStack>
                        </HStack>
                      </ListRow>
                    ))}
                  </ListRows>
                )}
              </VStack>

              <Divider />

              <HStack gap={2} hAlign="end">
                <Button variant="secondary" label="取消" onClick={onClose} />
                <Button
                  variant="primary"
                  label={
                    saveMutation.isPending
                      ? '保存中…'
                      : isEdit
                        ? '保存修改'
                        : '创建成员'
                  }
                  isDisabled={saveMutation.isPending}
                  onClick={() => saveMutation.mutate()}
                />
              </HStack>
            </VStack>
          </LayoutContent>
        }
      />
    </Drawer>
  )
}

export function MemberDirectoryPanel({
  user,
  onManageDepartments,
}: {
  user: UserInfo
  onManageDepartments?: () => void
}) {
  const cache = useQueryClient()
  const usersQuery = useQuery({
    queryKey: ['directory', 'users'],
    queryFn: () => request<Member[]>('/auth/users'),
  })
  const rolesQuery = useQuery({
    queryKey: ['governance', 'rbac', 'roles'],
    queryFn: listRbacRoles,
  })
  const departmentsQuery = useQuery({
    queryKey: ['governance', 'rbac', 'departments'],
    queryFn: listDepartments,
  })

  const [keyword, setKeyword] = useState('')
  const [deptFilter, setDeptFilter] = useState('all')
  const [roleFilter, setRoleFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editingMember, setEditingMember] = useState<Member | null>(null)
  const [resetMember, setResetMember] = useState<Member | null>(null)
  const [toggleError, setToggleError] = useState<string | null>(null)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  const toggleActiveMutation = useMutation({
    mutationFn: async ({
      member,
      nextActive,
    }: {
      member: Member
      nextActive: boolean
    }) => {
      setToggleError(null)
      setTogglingId(member.id)
      await request(`/auth/users/${encodeURIComponent(member.id)}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: nextActive }),
      })
      await cache.invalidateQueries({ queryKey: ['directory', 'users'] })
      await cache.invalidateQueries({
        queryKey: ['governance', 'rbac', 'roles'],
      })
    },
    onError: (err) => {
      setToggleError(err instanceof Error ? err.message : '状态切换失败')
    },
    onSettled: () => setTogglingId(null),
  })

  const members = usersQuery.data ?? []
  const rolesList = rolesQuery.data ?? []

  const departments = useMemo(
    () => (departmentsQuery.data ?? []).map((d) => d.name),
    [departmentsQuery.data],
  )

  const missingDeptMembers = useMemo(
    () =>
      members.filter(
        (m) =>
          m.is_active && m.data_scope === 'department' && !m.department?.trim(),
      ),
    [members],
  )

  const filteredMembers = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return members.filter((m) => {
      if (kw) {
        const hit =
          m.display_name.toLowerCase().includes(kw) ||
          m.email.toLowerCase().includes(kw) ||
          (m.department ?? '').toLowerCase().includes(kw)
        if (!hit) return false
      }
      if (deptFilter === '__unassigned__') {
        if (m.department?.trim()) return false
      } else if (deptFilter !== 'all' && m.department !== deptFilter) {
        return false
      }
      if (roleFilter !== 'all') {
        const userRoleCodes = m.roles?.length ? m.roles : [m.role]
        if (!userRoleCodes.includes(roleFilter)) return false
      }
      if (statusFilter === 'active' && !m.is_active) return false
      if (statusFilter === 'inactive' && m.is_active) return false
      return true
    })
  }, [deptFilter, keyword, members, roleFilter, statusFilter])

  const actionsRef = useRef({
    onToggleActive: (member: Member, nextActive: boolean) =>
      toggleActiveMutation.mutate({ member, nextActive }),
    onEdit: (member: Member) => {
      setEditingMember(member)
      setDrawerOpen(true)
    },
    onResetPassword: (member: Member) => setResetMember(member),
  })
  actionsRef.current = {
    onToggleActive: (member, nextActive) =>
      toggleActiveMutation.mutate({ member, nextActive }),
    onEdit: (member) => {
      setEditingMember(member)
      setDrawerOpen(true)
    },
    onResetPassword: (member) => setResetMember(member),
  }
  const columns = useMemo(
    () =>
      buildMemberColumns({
        currentUserId: user.id,
        togglingId,
        onToggleActive: (member, nextActive) =>
          actionsRef.current.onToggleActive(member, nextActive),
        onEdit: (member) => actionsRef.current.onEdit(member),
        onResetPassword: (member) => actionsRef.current.onResetPassword(member),
      }),
    [togglingId, user.id],
  )
  const { columnResize } = useTableResize('members_directory', columns)

  if (usersQuery.isPending) {
    return (
      <HStack hAlign="center" padding={8}>
        <Spinner label="正在读取成员列表…" />
      </HStack>
    )
  }
  if (usersQuery.isError) {
    return (
      <Banner
        status="error"
        title="成员读取失败"
        description={usersQuery.error.message}
      />
    )
  }

  return (
    <VStack gap={3}>
      {missingDeptMembers.length > 0 && (
        <Banner
          status="warning"
          title={`有 ${missingDeptMembers.length} 位按部门查看项目的成员未设置部门`}
          description="商务主管或产品经理未分配部门时，将无法查看或审核对应部门的项目。"
          endContent={
            <Button
              size="sm"
              variant="secondary"
              label="筛出未分配成员"
              onClick={() => setDeptFilter('__unassigned__')}
            />
          }
        />
      )}

      {toggleError && (
        <Banner
          status="error"
          title="操作被拦截"
          description={toggleError}
          isDismissable
          onDismiss={() => setToggleError(null)}
        />
      )}

      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <TextInput
            label="搜索成员"
            isLabelHidden
            size="sm"
            value={keyword}
            onChange={setKeyword}
            placeholder="搜姓名、邮箱或部门…"
            startIcon={MagnifyingGlassIcon}
            hasClear
            width={220}
          />
          <Selector
            label="部门筛选"
            isLabelHidden
            size="sm"
            value={deptFilter}
            onChange={setDeptFilter}
            options={[
              { value: 'all', label: '全部部门' },
              { value: '__unassigned__', label: '未分配部门' },
              ...departments.map((d) => ({ value: d, label: d })),
            ]}
          />
          <Selector
            label="角色筛选"
            isLabelHidden
            size="sm"
            value={roleFilter}
            onChange={setRoleFilter}
            options={[
              { value: 'all', label: '全部角色' },
              ...rolesList.map((r) => ({ value: r.code, label: r.name })),
            ]}
          />
          <SegmentedControl
            label="账号状态"
            size="sm"
            value={statusFilter}
            onChange={(val) => setStatusFilter(val as StatusFilter)}
          >
            <SegmentedControlItem
              value="all"
              label={`全部 ${members.length}`}
            />
            <SegmentedControlItem value="active" label="启用" />
            <SegmentedControlItem value="inactive" label="停用" />
          </SegmentedControl>
        </HStack>

        <Button
          size="sm"
          variant="primary"
          label="新增成员"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={() => {
            setEditingMember(null)
            setDrawerOpen(true)
          }}
        />
      </HStack>

      {filteredMembers.length === 0 ? (
        <Card padding={4}>
          <EmptyState
            title="没有匹配的成员"
            description="尝试清空筛选条件，或点击右上角新增成员。"
            actions={
              <Button
                size="sm"
                variant="secondary"
                label="重置筛选"
                onClick={() => {
                  setKeyword('')
                  setDeptFilter('all')
                  setRoleFilter('all')
                  setStatusFilter('all')
                }}
              />
            }
          />
        </Card>
      ) : (
        <Card padding={0}>
          <Table
            idKey="id"
            data={filteredMembers}
            columns={columns}
            density="compact"
            hasHover
            plugins={{ columnResize }}
          />
        </Card>
      )}

      <MemberEditorDrawer
        key={`${editingMember?.id ?? 'create'}-${drawerOpen ? 'open' : 'closed'}`}
        isOpen={drawerOpen}
        editingMember={editingMember}
        currentUserId={user.id}
        roles={rolesList}
        departments={departments}
        onManageDepartments={onManageDepartments}
        onClose={() => {
          setDrawerOpen(false)
          setEditingMember(null)
        }}
      />

      <ResetPasswordDialog
        member={resetMember}
        onClose={() => setResetMember(null)}
      />
    </VStack>
  )
}
