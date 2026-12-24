import {
  Button,
  Card,
  Divider,
  Grid,
  Heading,
  HStack,
  Icon,
  StackItem,
  StatusDot,
  Table,
  Text,
  TextInput,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { ClickableCard } from '@astryxdesign/core/ClickableCard'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { List, ListItem } from '@astryxdesign/core/List'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { TextArea } from '@astryxdesign/core/TextArea'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import {
  ArrowUturnLeftIcon,
  CheckIcon,
  DocumentDuplicateIcon,
  PlusIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import * as stylex from '@stylexjs/stylex'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  CANONICAL_PERMISSION_DOMAINS,
  DATA_SCOPE_OPTIONS,
  type DataScope,
  dataScopeLabel,
  listRbacPermissions,
} from '../../api/governance'
import type { RbacRole } from '../../api/governanceRbac'
import * as rbacApi from '../../api/governanceRbac'
import { useTableResize } from '../../shared/ui'
import { buildRbacMatrixColumns, type MatrixRow } from './rbacMatrixColumns'

type ViewMode = 'editor' | 'matrix'

type RoleDraft = {
  roleId: string
  name: string
  description: string
  dataScope: DataScope
  permissions: string[]
}

const layoutStyles = stylex.create({
  split: {
    alignItems: 'flex-start',
    width: '100%',
    '@media (max-width: 960px)': {
      flexDirection: 'column',
    },
  },
  sidebar: {
    width: '17rem',
    flexShrink: 0,
    '@media (max-width: 960px)': {
      width: '100%',
    },
  },
  detail: {
    flex: 1,
    minWidth: 0,
    width: '100%',
  },
  roleItemSelected: {
    backgroundColor: colorVars['--color-background-surface'],
    borderRadius: radiusVars['--radius-element'],
    fontWeight: 600,
  },
})

function sameStringSet(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false
  const setA = new Set(a)
  return b.every((item) => setA.has(item))
}

function CreateRoleDialog({
  isOpen,
  roles,
  sourceRole,
  onClose,
  onCreated,
}: {
  isOpen: boolean
  roles: RbacRole[]
  sourceRole: RbacRole | null
  onClose: () => void
  onCreated: (created: RbacRole) => void
}) {
  const cache = useQueryClient()
  const [templateRoleId, setTemplateRoleId] = useState(sourceRole?.id ?? '')
  const [name, setName] = useState(
    sourceRole ? `${sourceRole.name}（副本）` : '',
  )
  const [code, setCode] = useState(sourceRole ? `${sourceRole.code}_copy` : '')
  const [description, setDescription] = useState(sourceRole?.description ?? '')
  const [dataScope, setDataScope] = useState<DataScope>(
    sourceRole?.data_scope ?? 'own',
  )
  const [error, setError] = useState<string | null>(null)

  const templateRole = useMemo(
    () => roles.find((r) => r.id === templateRoleId) ?? null,
    [roles, templateRoleId],
  )

  const handleTemplateChange = (nextId: string) => {
    setTemplateRoleId(nextId)
    const found = roles.find((r) => r.id === nextId)
    if (found) {
      setDataScope(found.data_scope)
      if (!description.trim() && found.description) {
        setDescription(found.description)
      }
    }
  }

  const createMutation = useMutation({
    mutationFn: async () => {
      const trimmedName = name.trim()
      const trimmedCode = code.trim().toLowerCase()
      if (!trimmedName) throw new Error('请填写角色名称')
      if (!trimmedCode) throw new Error('请填写角色标识（英文、数字或下划线）')
      const basePermissions = templateRole
        ? [...templateRole.permissions]
        : ['project.view']
      const created = await rbacApi.createRbacRole({
        code: trimmedCode,
        name: trimmedName,
        description: description.trim() || null,
        data_scope: dataScope,
        permissions: basePermissions,
      })
      await cache.invalidateQueries({
        queryKey: ['governance', 'rbac', 'roles'],
      })
      onCreated(created)
      onClose()
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : '创建角色失败')
    },
  })

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      purpose="form"
      width="min(32rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title={
            sourceRole ? `复制角色 · ${sourceRole.name}` : '新建自定义角色'
          }
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
        <VStack gap={3} padding={4}>
          {error && (
            <Banner status="error" title="无法创建" description={error} />
          )}
          <Selector
            label="权限模板起点"
            value={templateRoleId}
            onChange={handleTemplateChange}
            options={[
              { value: '', label: '空白角色（仅含查看项目）' },
              ...roles.map((r) => ({
                value: r.id,
                label: `复制「${r.name}」（${r.permissions.length} 项权限）`,
              })),
            ]}
          />
          <TextInput
            label="角色名称"
            value={name}
            onChange={setName}
            placeholder="例如：大客户售前总监"
            width="100%"
          />
          <TextInput
            label="角色标识（唯一编码）"
            value={code}
            onChange={setCode}
            placeholder="例如：presale_director"
            width="100%"
          />
          <TextArea
            label="职责说明"
            value={description}
            onChange={setDescription}
            placeholder="简述适用岗位与职责"
            width="100%"
          />
          <Selector
            label="项目数据范围"
            value={dataScope}
            onChange={(val) => setDataScope(val as DataScope)}
            options={DATA_SCOPE_OPTIONS.map((opt) => ({
              value: opt.value,
              label: `${opt.label} · ${opt.description}`,
            }))}
          />
          <HStack gap={2} hAlign="end">
            <Button variant="secondary" label="取消" onClick={onClose} />
            <Button
              variant="primary"
              label={createMutation.isPending ? '创建中…' : '创建并配置权限'}
              isDisabled={createMutation.isPending}
              onClick={() => createMutation.mutate()}
            />
          </HStack>
        </VStack>
      </VStack>
    </Dialog>
  )
}

export function RbacRolesPanel() {
  const cache = useQueryClient()
  const rolesQuery = useQuery({
    queryKey: ['governance', 'rbac', 'roles'],
    queryFn: rbacApi.listRbacRoles,
  })
  const permissionsQuery = useQuery({
    queryKey: ['governance', 'rbac', 'permissions'],
    queryFn: listRbacPermissions,
  })

  const roles = rolesQuery.data ?? []
  const domains = permissionsQuery.data ?? CANONICAL_PERMISSION_DOMAINS
  const totalPermissionCount = useMemo(
    () => domains.reduce((sum, group) => sum + group.permissions.length, 0),
    [domains],
  )

  const [viewMode, setViewMode] = useState<ViewMode>('editor')
  const [selectedRoleId, setSelectedRoleId] = useState<string>('')
  const [draft, setDraft] = useState<RoleDraft | null>(null)
  const [saveNotice, setSaveNotice] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [cloneSource, setCloneSource] = useState<RbacRole | null>(null)
  const [deletingRole, setDeletingRole] = useState<RbacRole | null>(null)

  const activeRole = useMemo(() => {
    if (!roles.length) return null
    return roles.find((r) => r.id === selectedRoleId) ?? roles[0]
  }, [roles, selectedRoleId])

  const effectiveDraft: RoleDraft | null = useMemo(() => {
    if (!activeRole) return null
    if (draft && draft.roleId === activeRole.id) return draft
    return {
      roleId: activeRole.id,
      name: activeRole.name,
      description: activeRole.description ?? '',
      dataScope: activeRole.data_scope,
      permissions: [...activeRole.permissions],
    }
  }, [activeRole, draft])

  const isDirty = useMemo(() => {
    if (!activeRole || !effectiveDraft) return false
    return (
      effectiveDraft.name.trim() !== activeRole.name ||
      effectiveDraft.description.trim() !== (activeRole.description ?? '') ||
      effectiveDraft.dataScope !== activeRole.data_scope ||
      !sameStringSet(effectiveDraft.permissions, activeRole.permissions)
    )
  }, [activeRole, effectiveDraft])

  const isLockedAdmin = Boolean(
    activeRole?.is_system && activeRole.code === 'admin',
  )

  const updateDraft = (updater: (prev: RoleDraft) => RoleDraft) => {
    if (!effectiveDraft) return
    setSaveNotice(null)
    setSaveError(null)
    setDraft(updater(effectiveDraft))
  }

  const togglePermission = (permCode: string, checked: boolean) => {
    if (isLockedAdmin && permCode === 'rbac.manage' && !checked) return
    updateDraft((prev) => {
      const next = new Set(prev.permissions)
      if (checked) {
        next.add(permCode)
      } else {
        next.delete(permCode)
      }
      return { ...prev, permissions: Array.from(next) }
    })
  }

  const toggleDomainPermissions = (permCodes: string[], selectAll: boolean) => {
    updateDraft((prev) => {
      const next = new Set(prev.permissions)
      for (const permCode of permCodes) {
        if (isLockedAdmin && permCode === 'rbac.manage' && !selectAll) continue
        if (selectAll) {
          next.add(permCode)
        } else {
          next.delete(permCode)
        }
      }
      return { ...prev, permissions: Array.from(next) }
    })
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!activeRole || !effectiveDraft) return
      const trimmedName = effectiveDraft.name.trim()
      if (!trimmedName) throw new Error('角色名称不能为空')
      await rbacApi.updateRbacRole(activeRole.id, {
        name: trimmedName,
        description: effectiveDraft.description.trim() || null,
        data_scope: effectiveDraft.dataScope,
        permissions: effectiveDraft.permissions,
      })
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['governance', 'rbac', 'roles'] }),
        cache.invalidateQueries({ queryKey: ['directory', 'users'] }),
        cache.invalidateQueries({ queryKey: ['session'] }),
      ])
    },
    onSuccess: () => {
      setDraft(null)
      setSaveError(null)
      setSaveNotice(`已保存「${activeRole?.name ?? ''}」的权限配置。`)
    },
    onError: (err) => {
      setSaveError(err instanceof Error ? err.message : '保存失败')
    },
  })

  const resetMutation = useMutation({
    mutationFn: async (roleId: string) => {
      const updated = await rbacApi.resetRbacRole(roleId)
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['governance', 'rbac', 'roles'] }),
        cache.invalidateQueries({ queryKey: ['directory', 'users'] }),
        cache.invalidateQueries({ queryKey: ['session'] }),
      ])
      return updated
    },
    onSuccess: (updated) => {
      setDraft(null)
      setSaveError(null)
      setSaveNotice(`已将「${updated.name}」恢复为系统默认权限。`)
    },
    onError: (err) => {
      setSaveError(err instanceof Error ? err.message : '恢复默认失败')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (roleId: string) => rbacApi.deleteRbacRole(roleId),
    onSuccess: async () => {
      setDeletingRole(null)
      setDraft(null)
      setSelectedRoleId('')
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['governance', 'rbac', 'roles'] }),
        cache.invalidateQueries({ queryKey: ['directory', 'users'] }),
      ])
    },
  })

  const matrixRows: MatrixRow[] = useMemo(
    () => [
      {
        id: '__data_scope__',
        domainLabel: '数据隔离',
        permCode: '__data_scope__',
        permLabel: '项目数据范围',
        description: '控制该角色可见和可审核的项目范围',
      },
      ...domains.flatMap((group) =>
        group.permissions.map((perm) => ({
          id: perm.code,
          domainLabel: group.label,
          permCode: perm.code,
          permLabel: perm.label,
          description: perm.description,
        })),
      ),
    ],
    [domains],
  )

  const matrixColumns = useMemo(() => buildRbacMatrixColumns(roles), [roles])
  const { columnResize } = useTableResize('rbac_matrix', matrixColumns)
  if (rolesQuery.isPending) {
    return (
      <HStack hAlign="center" padding={8}>
        <Spinner label="正在读取角色权限配置…" />
      </HStack>
    )
  }

  if (rolesQuery.isError) {
    return (
      <Banner
        status="error"
        title="角色列表读取失败"
        description={
          rolesQuery.error instanceof Error
            ? rolesQuery.error.message
            : '请稍后重试'
        }
        endContent={
          <Button
            size="sm"
            variant="secondary"
            label="重试"
            onClick={() => void rolesQuery.refetch()}
          />
        }
      />
    )
  }

  if (roles.length === 0) {
    return (
      <Card padding={4}>
        <EmptyState
          title="暂无角色数据"
          description="新建自定义角色，或刷新加载系统预置角色。"
          actions={
            <Button
              variant="secondary"
              label="刷新角色列表"
              onClick={() => void rolesQuery.refetch()}
            />
          }
        />
      </Card>
    )
  }

  const selectedSet = new Set(effectiveDraft?.permissions ?? [])

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <SegmentedControl
            label="权限视图切换"
            size="sm"
            value={viewMode}
            onChange={(val) => setViewMode(val as ViewMode)}
          >
            <SegmentedControlItem value="editor" label="角色配置" />
            <SegmentedControlItem value="matrix" label="权限对比矩阵" />
          </SegmentedControl>
          <Text type="supporting" hasTabularNumbers>
            {roles.length} 个角色 · {totalPermissionCount} 项权限
          </Text>
        </HStack>

        <Button
          size="sm"
          variant="primary"
          label="新建角色"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={() => {
            setCloneSource(null)
            setCreateOpen(true)
          }}
        />
      </HStack>

      {viewMode === 'matrix' ? (
        <Card padding={0}>
          <Table<MatrixRow>
            idKey="id"
            data={matrixRows}
            columns={matrixColumns}
            density="compact"
            hasHover
            textOverflow="wrap"
            plugins={{ columnResize }}
          />
        </Card>
      ) : (
        <HStack gap={4} xstyle={layoutStyles.split}>
          <StackItem size="static" xstyle={layoutStyles.sidebar}>
            <Card padding={3}>
              <VStack gap={1}>
                <HStack paddingInline={2} paddingBlock={1}>
                  <Text type="supporting" weight="semibold">
                    全部角色
                  </Text>
                </HStack>
                <List density="compact">
                  {roles.map((role) => {
                    const isSelected = activeRole?.id === role.id
                    return (
                      <ListItem
                        key={role.id}
                        label={role.name}
                        description={`${dataScopeLabel(role.data_scope)} · ${role.permissions.length} 项权限`}
                        isSelected={isSelected}
                        xstyle={[isSelected && layoutStyles.roleItemSelected]}
                        endContent={
                          <Text type="supporting" hasTabularNumbers>
                            {role.member_count ?? 0} 人
                          </Text>
                        }
                        onClick={() => {
                          setSelectedRoleId(role.id)
                          setDraft(null)
                          setSaveNotice(null)
                          setSaveError(null)
                        }}
                      />
                    )
                  })}
                </List>
              </VStack>
            </Card>
          </StackItem>

          <StackItem size="fill" xstyle={layoutStyles.detail}>
            {activeRole && effectiveDraft && (
              <VStack gap={3}>
                {saveNotice && (
                  <Banner
                    status="success"
                    title={saveNotice}
                    isDismissable
                    onDismiss={() => setSaveNotice(null)}
                  />
                )}
                {saveError && (
                  <Banner
                    status="error"
                    title="保存失败"
                    description={saveError}
                    isDismissable
                    onDismiss={() => setSaveError(null)}
                  />
                )}

                <Card padding={4}>
                  <VStack gap={3}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      wrap="wrap"
                      gap={2}
                    >
                      <HStack gap={2} vAlign="center" wrap="wrap">
                        <Heading level={3}>{activeRole.name}</Heading>
                        <Text type="code">{activeRole.code}</Text>
                        <Token
                          size="sm"
                          label={activeRole.is_system ? '系统预置' : '自定义'}
                        />
                        {isDirty && (
                          <HStack gap={1} vAlign="center">
                            <StatusDot variant="warning" label="有未保存更改" />
                            <Text type="supporting">未保存</Text>
                          </HStack>
                        )}
                      </HStack>

                      <HStack gap={2} wrap="wrap">
                        {isDirty && (
                          <>
                            <Button
                              size="sm"
                              variant="ghost"
                              label="放弃"
                              onClick={() => setDraft(null)}
                            />
                            <Button
                              size="sm"
                              variant="primary"
                              label={
                                saveMutation.isPending ? '保存中…' : '保存更改'
                              }
                              isDisabled={saveMutation.isPending}
                              onClick={() => saveMutation.mutate()}
                            />
                          </>
                        )}
                        <Button
                          size="sm"
                          variant="secondary"
                          label="复制"
                          icon={<Icon icon={DocumentDuplicateIcon} size="sm" />}
                          onClick={() => {
                            setCloneSource(activeRole)
                            setCreateOpen(true)
                          }}
                        />
                        {activeRole.is_system ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            label="恢复默认"
                            icon={<Icon icon={ArrowUturnLeftIcon} size="sm" />}
                            isLoading={resetMutation.isPending}
                            onClick={() => resetMutation.mutate(activeRole.id)}
                          />
                        ) : (
                          <Button
                            size="sm"
                            variant="ghost"
                            label="删除"
                            icon={<Icon icon={TrashIcon} size="sm" />}
                            onClick={() => setDeletingRole(activeRole)}
                          />
                        )}
                      </HStack>
                    </HStack>

                    <Grid columns={{ minWidth: 220, max: 2 }} gap={3}>
                      <TextInput
                        label="角色名称"
                        value={effectiveDraft.name}
                        onChange={(val) =>
                          updateDraft((prev) => ({ ...prev, name: val }))
                        }
                        width="100%"
                      />
                      <TextInput
                        label="职责说明"
                        value={effectiveDraft.description}
                        onChange={(val) =>
                          updateDraft((prev) => ({ ...prev, description: val }))
                        }
                        placeholder="简述该角色的适用岗位"
                        width="100%"
                      />
                    </Grid>

                    {activeRole.members && (
                      <HStack gap={2} vAlign="center" wrap="wrap">
                        <Text type="supporting">
                          当前成员（{activeRole.members.length}）：
                        </Text>
                        {activeRole.members.length === 0 ? (
                          <Text type="supporting">暂无成员绑定此角色</Text>
                        ) : (
                          activeRole.members.map((m) => (
                            <Token
                              key={m.id}
                              size="sm"
                              label={
                                m.department
                                  ? `${m.display_name} · ${m.department}`
                                  : m.display_name
                              }
                            />
                          ))
                        )}
                      </HStack>
                    )}

                    <Divider />

                    <VStack gap={2}>
                      <HStack
                        hAlign="between"
                        vAlign="center"
                        wrap="wrap"
                        gap={2}
                      >
                        <Text type="body" weight="semibold">
                          项目数据范围
                        </Text>
                        <Text type="supporting">
                          设为「本部门」时，成员只能查看和审核所属部门的项目
                        </Text>
                      </HStack>
                      <Grid columns={{ minWidth: 160, max: 3 }} gap={2}>
                        {DATA_SCOPE_OPTIONS.map((option) => {
                          const selected =
                            effectiveDraft.dataScope === option.value
                          const disabled =
                            isLockedAdmin && option.value !== 'all'
                          return (
                            <ClickableCard
                              key={option.value}
                              label={option.label}
                              padding={3}
                              variant={selected ? 'blue' : 'default'}
                              isDisabled={disabled}
                              onClick={() => {
                                if (!disabled) {
                                  updateDraft((prev) => ({
                                    ...prev,
                                    dataScope: option.value,
                                  }))
                                }
                              }}
                            >
                              <VStack gap={1}>
                                <HStack hAlign="between" vAlign="center">
                                  <Text type="body" weight="semibold">
                                    {option.label}
                                  </Text>
                                  {selected && (
                                    <Icon
                                      icon={CheckIcon}
                                      size="sm"
                                      color="accent"
                                    />
                                  )}
                                </HStack>
                                <Text type="supporting">
                                  {option.description}
                                </Text>
                              </VStack>
                            </ClickableCard>
                          )
                        })}
                      </Grid>
                    </VStack>
                  </VStack>
                </Card>

                <Card padding={4}>
                  <VStack gap={3}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      wrap="wrap"
                      gap={2}
                    >
                      <Heading level={3}>功能权限配置</Heading>
                      <Text type="supporting" hasTabularNumbers>
                        已启用 {effectiveDraft.permissions.length} /{' '}
                        {totalPermissionCount} 项
                      </Text>
                    </HStack>

                    <Grid columns={{ minWidth: 280, max: 2 }} gap={3}>
                      {domains.map((group) => {
                        const domainCodes = group.permissions.map((p) => p.code)
                        const checkedCount = domainCodes.filter((permCode) =>
                          selectedSet.has(permCode),
                        ).length
                        const allChecked =
                          domainCodes.length > 0 &&
                          checkedCount === domainCodes.length
                        return (
                          <VStack key={group.domain} gap={2}>
                            <HStack
                              hAlign="between"
                              vAlign="center"
                              wrap="wrap"
                              gap={2}
                            >
                              <HStack gap={2} vAlign="center">
                                <Text type="body" weight="semibold">
                                  {group.label}
                                </Text>
                                <Text type="supporting" hasTabularNumbers>
                                  {checkedCount}/{domainCodes.length}
                                </Text>
                              </HStack>
                              <Button
                                size="sm"
                                variant="ghost"
                                label={allChecked ? '清空' : '全选'}
                                onClick={() =>
                                  toggleDomainPermissions(
                                    domainCodes,
                                    !allChecked,
                                  )
                                }
                              />
                            </HStack>
                            <Divider />
                            <VStack gap={2}>
                              {group.permissions.map((perm) => {
                                const lockedPerm =
                                  isLockedAdmin && perm.code === 'rbac.manage'
                                return (
                                  <CheckboxInput
                                    key={perm.code}
                                    label={perm.label}
                                    description={
                                      lockedPerm
                                        ? '管理员必留权限（防止误锁死）'
                                        : perm.description
                                    }
                                    value={selectedSet.has(perm.code)}
                                    isDisabled={lockedPerm}
                                    onChange={(checked) =>
                                      togglePermission(perm.code, checked)
                                    }
                                  />
                                )
                              })}
                            </VStack>
                          </VStack>
                        )
                      })}
                    </Grid>

                    {isDirty && (
                      <>
                        <Divider />
                        <HStack hAlign="end" gap={2}>
                          <Button
                            size="sm"
                            variant="secondary"
                            label="放弃修改"
                            onClick={() => setDraft(null)}
                          />
                          <Button
                            size="sm"
                            variant="primary"
                            label={
                              saveMutation.isPending
                                ? '保存中…'
                                : '保存权限更改'
                            }
                            isDisabled={saveMutation.isPending}
                            onClick={() => saveMutation.mutate()}
                          />
                        </HStack>
                      </>
                    )}
                  </VStack>
                </Card>
              </VStack>
            )}
          </StackItem>
        </HStack>
      )}

      <CreateRoleDialog
        key={`${cloneSource?.id ?? 'new'}-${createOpen ? 'open' : 'closed'}`}
        isOpen={createOpen}
        roles={roles}
        sourceRole={cloneSource}
        onClose={() => {
          setCreateOpen(false)
          setCloneSource(null)
        }}
        onCreated={(created) => {
          setSelectedRoleId(created.id)
          setViewMode('editor')
          setDraft(null)
          setSaveNotice(`已创建角色「${created.name}」，可继续微调权限。`)
        }}
      />

      <Dialog
        isOpen={Boolean(deletingRole)}
        onOpenChange={(open) => {
          if (!open) setDeletingRole(null)
        }}
        width="min(28rem, 92vw)"
      >
        <VStack gap={0}>
          <DialogHeader
            title="删除自定义角色"
            onOpenChange={(open) => {
              if (!open) setDeletingRole(null)
            }}
          />
          <VStack gap={3} padding={4}>
            <Text type="body">
              确认删除「{deletingRole?.name}
              」？已绑定成员的该角色关系将一并移除。
            </Text>
            {deleteMutation.isError && (
              <Banner
                status="error"
                title="删除失败"
                description={
                  deleteMutation.error instanceof Error
                    ? deleteMutation.error.message
                    : '请稍后重试'
                }
              />
            )}
            <HStack gap={2} hAlign="end">
              <Button
                variant="secondary"
                label="取消"
                onClick={() => setDeletingRole(null)}
              />
              <Button
                variant="primary"
                label={deleteMutation.isPending ? '删除中…' : '确认删除'}
                isDisabled={deleteMutation.isPending || !deletingRole}
                onClick={() => {
                  if (deletingRole) deleteMutation.mutate(deletingRole.id)
                }}
              />
            </HStack>
          </VStack>
        </VStack>
      </Dialog>
    </VStack>
  )
}
