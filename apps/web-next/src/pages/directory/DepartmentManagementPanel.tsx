import {
  Button,
  Card,
  HStack,
  Icon,
  Table,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { TextArea } from '@astryxdesign/core/TextArea'
import { MagnifyingGlassIcon, PlusIcon } from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import {
  createDepartment,
  type DepartmentItem,
  deleteDepartment,
  listDepartments,
  updateDepartment,
} from '../../api/governanceRbac'
import { useTableResize } from '../../shared/ui'
import { buildDepartmentColumns } from './departmentColumns'

function DepartmentEditorDialog({
  isOpen,
  editing,
  onClose,
}: {
  isOpen: boolean
  editing: DepartmentItem | null
  onClose: () => void
}) {
  const cache = useQueryClient()
  const isEdit = Boolean(editing)
  const [name, setName] = useState(editing?.name ?? '')
  const [description, setDescription] = useState(editing?.description ?? '')
  const [error, setError] = useState<string | null>(null)

  const saveMutation = useMutation({
    mutationFn: async () => {
      const trimmed = name.trim()
      if (!trimmed) throw new Error('请填写部门名称')
      if (isEdit && editing) {
        await updateDepartment(editing.id, {
          name: trimmed,
          description: description.trim() || null,
        })
      } else {
        await createDepartment({
          name: trimmed,
          description: description.trim() || null,
        })
      }
      await Promise.all([
        cache.invalidateQueries({
          queryKey: ['governance', 'rbac', 'departments'],
        }),
        cache.invalidateQueries({ queryKey: ['directory', 'users'] }),
        cache.invalidateQueries({ queryKey: ['governance', 'rbac', 'roles'] }),
      ])
      onClose()
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : '保存部门失败')
    },
  })

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      purpose="form"
      width="min(30rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title={isEdit ? `编辑部门 · ${editing?.name}` : '新建部门'}
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
        <VStack gap={3} padding={4}>
          {error && (
            <Banner status="error" title="无法保存" description={error} />
          )}
          <TextInput
            label="部门名称"
            value={name}
            onChange={(val) => {
              setError(null)
              setName(val)
            }}
            placeholder="例如：华东商务一组"
            width="100%"
          />
          <TextArea
            label="部门说明（选填）"
            value={description}
            onChange={setDescription}
            placeholder="简述负责区域或业务线"
            width="100%"
          />
          {isEdit && (
            <Text type="supporting">
              修改部门名称后，该部门下现有成员与项目的部门归属会自动同步更新。
            </Text>
          )}
          <HStack gap={2} hAlign="end">
            <Button variant="secondary" label="取消" onClick={onClose} />
            <Button
              variant="primary"
              label={
                saveMutation.isPending
                  ? '保存中…'
                  : isEdit
                    ? '保存修改'
                    : '创建部门'
              }
              isDisabled={saveMutation.isPending || !name.trim()}
              onClick={() => saveMutation.mutate()}
            />
          </HStack>
        </VStack>
      </VStack>
    </Dialog>
  )
}

export function DepartmentManagementPanel() {
  const cache = useQueryClient()
  const departmentsQuery = useQuery({
    queryKey: ['governance', 'rbac', 'departments'],
    queryFn: listDepartments,
  })

  const [keyword, setKeyword] = useState('')
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingDept, setEditingDept] = useState<DepartmentItem | null>(null)
  const [deletingDept, setDeletingDept] = useState<DepartmentItem | null>(null)

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteDepartment(id),
    onSuccess: async () => {
      setDeletingDept(null)
      await cache.invalidateQueries({
        queryKey: ['governance', 'rbac', 'departments'],
      })
    },
  })

  const departments = departmentsQuery.data ?? []
  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    if (!kw) return departments
    return departments.filter(
      (d) =>
        d.name.toLowerCase().includes(kw) ||
        (d.description ?? '').toLowerCase().includes(kw),
    )
  }, [departments, keyword])

  const actionsRef = useRef({
    onEdit: (dept: DepartmentItem) => {
      setEditingDept(dept)
      setEditorOpen(true)
    },
    onDelete: (dept: DepartmentItem) => {
      deleteMutation.reset()
      setDeletingDept(dept)
    },
  })
  actionsRef.current = {
    onEdit: (dept) => {
      setEditingDept(dept)
      setEditorOpen(true)
    },
    onDelete: (dept) => {
      deleteMutation.reset()
      setDeletingDept(dept)
    },
  }
  const columns = useMemo(
    () =>
      buildDepartmentColumns({
        onEdit: (dept) => actionsRef.current.onEdit(dept),
        onDelete: (dept) => actionsRef.current.onDelete(dept),
      }),
    [],
  )
  const { columnResize } = useTableResize('departments_directory', columns)

  if (departmentsQuery.isPending) {
    return (
      <HStack hAlign="center" padding={8}>
        <Spinner label="正在读取部门列表…" />
      </HStack>
    )
  }

  if (departmentsQuery.isError) {
    return (
      <Banner
        status="error"
        title="部门列表读取失败"
        description={
          departmentsQuery.error instanceof Error
            ? departmentsQuery.error.message
            : '请稍后重试'
        }
        endContent={
          <Button
            size="sm"
            variant="secondary"
            label="重试"
            onClick={() => void departmentsQuery.refetch()}
          />
        }
      />
    )
  }

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <TextInput
            label="搜索部门"
            isLabelHidden
            size="sm"
            value={keyword}
            onChange={setKeyword}
            placeholder="搜索部门名称或说明…"
            startIcon={MagnifyingGlassIcon}
            hasClear
            width={240}
          />
          <Text type="supporting" hasTabularNumbers>
            共 {departments.length} 个部门
          </Text>
        </HStack>

        <Button
          size="sm"
          variant="primary"
          label="新建部门"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={() => {
            setEditingDept(null)
            setEditorOpen(true)
          }}
        />
      </HStack>

      {filtered.length === 0 ? (
        <Card padding={4}>
          <EmptyState
            title={departments.length === 0 ? '尚未创建部门' : '没有匹配的部门'}
            description={
              departments.length === 0
                ? '由管理员创建部门后，即可在成员管理中为商务和主管分配所属部门。'
                : '清空搜索词后查看全部部门。'
            }
            actions={
              departments.length === 0 ? (
                <Button
                  size="sm"
                  variant="primary"
                  label="新建部门"
                  onClick={() => {
                    setEditingDept(null)
                    setEditorOpen(true)
                  }}
                />
              ) : (
                <Button
                  size="sm"
                  variant="secondary"
                  label="清空搜索"
                  onClick={() => setKeyword('')}
                />
              )
            }
          />
        </Card>
      ) : (
        <Card padding={0}>
          <Table<DepartmentItem>
            idKey="id"
            data={filtered}
            columns={columns}
            density="compact"
            hasHover
            textOverflow="wrap"
            plugins={{ columnResize }}
          />
        </Card>
      )}

      <DepartmentEditorDialog
        key={`${editingDept?.id ?? 'create'}-${editorOpen ? 'open' : 'closed'}`}
        isOpen={editorOpen}
        editing={editingDept}
        onClose={() => {
          setEditorOpen(false)
          setEditingDept(null)
        }}
      />

      <Dialog
        isOpen={Boolean(deletingDept)}
        onOpenChange={(open) => {
          if (!open) setDeletingDept(null)
        }}
        width="min(28rem, 92vw)"
      >
        <VStack gap={0}>
          <DialogHeader
            title="删除部门"
            onOpenChange={(open) => {
              if (!open) setDeletingDept(null)
            }}
          />
          <VStack gap={3} padding={4}>
            <Text type="body">确认删除部门「{deletingDept?.name}」？</Text>
            {deleteMutation.isError && (
              <Banner
                status="error"
                title="无法删除"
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
                onClick={() => setDeletingDept(null)}
              />
              <Button
                variant="primary"
                label={deleteMutation.isPending ? '删除中…' : '确认删除'}
                isDisabled={deleteMutation.isPending || !deletingDept}
                onClick={() => {
                  if (deletingDept) deleteMutation.mutate(deletingDept.id)
                }}
              />
            </HStack>
          </VStack>
        </VStack>
      </Dialog>
    </VStack>
  )
}
