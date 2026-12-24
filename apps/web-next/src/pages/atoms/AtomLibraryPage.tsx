import {
  Button,
  Card,
  Heading,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutHeader,
  Pagination,
  Table,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Selector } from '@astryxdesign/core/Selector'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { MagnifyingGlassIcon, PlusIcon } from '@heroicons/react/24/outline'
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { facets, type SearchHit, searchAtoms } from '../../api/client'
import { useTableResize } from '../../shared/ui'
import { AtomDetailDrawer } from './AtomDetailDrawer'
import { AtomEditorDrawer } from './AtomEditorDrawer'
import { makeAtomColumns } from './atomLibraryColumns'

const TABS: Array<{ value: string; label: string; status?: string }> = [
  { value: 'all', label: '全部标准功能' },
  { value: 'published', label: '已发布', status: 'published' },
  { value: 'draft', label: '草稿', status: 'draft' },
  { value: 'review', label: '待审', status: 'review' },
]

export function AtomLibraryPage() {
  const queryClient = useQueryClient()
  const [tab, setTab] = useState('all')
  const [input, setInput] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [familyId, setFamilyId] = useState('')
  const [terminal, setTerminal] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(50)
  const [selectedAtom, setSelectedAtom] = useState<string | null>(null)
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingAtomId, setEditingAtomId] = useState<string | null>(null)

  const columns = useMemo(() => makeAtomColumns(setSelectedAtom), [])
  const { columnResize, resetWidths, hasCustomWidths } = useTableResize(
    'atoms_library',
    columns,
  )
  const status = TABS.find((item) => item.value === tab)?.status

  const countQueries = useQueries({
    queries: TABS.map((item) => ({
      queryKey: ['atoms-count', item.value],
      queryFn: () =>
        searchAtoms({
          q: '',
          includeDrafts: true,
          limit: 1,
          offset: 0,
          status: item.status,
        }),
      staleTime: 60_000,
    })),
  })

  const facetQuery = useQuery({
    queryKey: ['atom-facets'],
    queryFn: () => facets(true),
    staleTime: 60_000,
  })

  const atoms = useQuery({
    queryKey: [
      'atoms',
      submitted,
      tab,
      familyId,
      terminal,
      role,
      page,
      pageSize,
    ],
    queryFn: () =>
      searchAtoms({
        q: submitted,
        includeDrafts: true,
        limit: pageSize,
        offset: (page - 1) * pageSize,
        status,
        familyId: familyId || undefined,
        terminal: terminal || undefined,
        role: role || undefined,
      }),
    placeholderData: (previous) => previous,
  })

  const total = atoms.data?.total ?? 0
  const items = atoms.data?.items ?? []
  const hasFilters = Boolean(familyId || terminal || role)

  const familyOptions =
    facetQuery.data?.families.map((item) => ({
      value: item.id,
      label: `${item.name}（${item.count}）`,
    })) ?? []
  const terminalOptions =
    facetQuery.data?.terminals.map((item) => ({
      value: item.value,
      label: `${item.value}（${item.count}）`,
    })) ?? []
  const roleOptions =
    facetQuery.data?.roles.map((item) => ({
      value: item.value,
      label: `${item.value}（${item.count}）`,
    })) ?? []

  const resetPage = () => setPage(1)

  const runSearch = () => {
    setSubmitted(input.trim())
    resetPage()
  }

  const clearFilters = () => {
    setFamilyId('')
    setTerminal('')
    setRole('')
    resetPage()
  }

  const clearAll = () => {
    setInput('')
    setSubmitted('')
    clearFilters()
  }

  const openCreateEditor = () => {
    setEditingAtomId(null)
    setEditorOpen(true)
  }

  const openEditEditor = (atomId: string) => {
    setSelectedAtom(null)
    setEditingAtomId(atomId)
    setEditorOpen(true)
  }

  const handleSaved = (savedAtomId: string) => {
    const wasEdit = Boolean(editingAtomId)
    setEditorOpen(false)
    setEditingAtomId(null)
    void queryClient.invalidateQueries({ queryKey: ['atoms'] })
    void queryClient.invalidateQueries({ queryKey: ['atoms-count'] })
    void queryClient.invalidateQueries({ queryKey: ['atom-facets'] })
    void queryClient.invalidateQueries({ queryKey: ['atom', savedAtomId] })
    void queryClient.invalidateQueries({
      queryKey: ['atom-editor-detail', savedAtomId],
    })
    void queryClient.invalidateQueries({
      queryKey: ['atom-lineage', savedAtomId],
    })
    if (wasEdit) {
      setSelectedAtom(savedAtomId)
    }
  }

  const suggestedSequence = (countQueries[0]?.data?.total ?? total) + 1

  return (
    <>
      <Layout
        height="fill"
        header={
          <LayoutHeader hasDivider padding={4}>
            <VStack gap={3}>
              <HStack vAlign="center" hAlign="between">
                <VStack gap={1}>
                  <Heading level={2}>标准功能库</Heading>
                  <Text type="supporting">共 {total} 条</Text>
                </VStack>
                <HStack gap={2}>
                  <Button
                    label="新建标准功能"
                    variant="primary"
                    size="sm"
                    icon={<Icon icon={PlusIcon} size="sm" />}
                    onClick={openCreateEditor}
                  />
                </HStack>
              </HStack>

              <TabList
                value={tab}
                onChange={(value) => {
                  setTab(value)
                  resetPage()
                }}
                size="sm"
              >
                {TABS.map((item, index) => (
                  <Tab
                    key={item.value}
                    value={item.value}
                    label={item.label}
                    endContent={
                      <Text type="supporting">
                        {countQueries[index]?.data?.total ?? '—'}
                      </Text>
                    }
                  />
                ))}
              </TabList>
            </VStack>
          </LayoutHeader>
        }
        content={
          <LayoutContent padding={4}>
            <VStack gap={3}>
              <HStack gap={2} vAlign="center" hAlign="between" wrap="wrap">
                <HStack gap={2} vAlign="center" wrap="wrap">
                  <TextInput
                    label="搜索标准功能"
                    isLabelHidden
                    size="sm"
                    value={input}
                    onChange={setInput}
                    onEnter={runSearch}
                    placeholder="搜编号、名称、模块"
                    startIcon={MagnifyingGlassIcon}
                    hasClear
                    width={300}
                  />
                  <Selector
                    label="功能模块"
                    isLabelHidden
                    placeholder="功能模块"
                    variant="secondary"
                    size="sm"
                    value={familyId}
                    onChange={(value) => {
                      setFamilyId(value ?? '')
                      resetPage()
                    }}
                    options={familyOptions}
                    hasClear
                    width={160}
                  />
                  <Selector
                    label="终端"
                    isLabelHidden
                    placeholder="终端"
                    variant="secondary"
                    size="sm"
                    value={terminal}
                    onChange={(value) => {
                      setTerminal(value ?? '')
                      resetPage()
                    }}
                    options={terminalOptions}
                    hasClear
                    width={130}
                  />
                  <Selector
                    label="角色"
                    isLabelHidden
                    placeholder="角色"
                    variant="secondary"
                    size="sm"
                    value={role}
                    onChange={(value) => {
                      setRole(value ?? '')
                      resetPage()
                    }}
                    options={roleOptions}
                    hasClear
                    width={130}
                  />
                  <Button
                    label="检索"
                    variant="secondary"
                    size="sm"
                    onClick={runSearch}
                  />
                  {hasFilters && (
                    <Button
                      label="清除筛选"
                      variant="ghost"
                      size="sm"
                      onClick={clearFilters}
                    />
                  )}
                </HStack>
                {hasCustomWidths && (
                  <Button
                    label="重置列宽"
                    variant="ghost"
                    size="sm"
                    onClick={resetWidths}
                  />
                )}
              </HStack>

              {atoms.isLoading && !atoms.data ? (
                <Text type="supporting">加载中…</Text>
              ) : atoms.error ? (
                <Text type="supporting">
                  加载失败：
                  {atoms.error instanceof Error
                    ? atoms.error.message
                    : '请稍后重试'}
                </Text>
              ) : items.length === 0 ? (
                <Card padding={4}>
                  <EmptyState
                    title="没有匹配的标准功能"
                    description="调整筛选条件，或换一个关键词。"
                    actions={
                      <Button
                        label="清除筛选"
                        variant="secondary"
                        onClick={clearAll}
                      />
                    }
                  />
                </Card>
              ) : (
                <Card padding={0}>
                  <Table<SearchHit>
                    data={items}
                    columns={columns}
                    idKey="atom_id"
                    hasHover
                    density="compact"
                    textOverflow="truncate"
                    plugins={{ columnResize }}
                    rowIndexStart={(page - 1) * pageSize + 1}
                    rowCount={total}
                  />
                </Card>
              )}

              <HStack vAlign="center" hAlign="between">
                <Text type="supporting">共 {total} 条</Text>
                <Pagination
                  page={page}
                  onChange={setPage}
                  totalItems={total}
                  pageSize={pageSize}
                  pageSizeOptions={[25, 50, 100]}
                  onPageSizeChange={(size) => {
                    setPageSize(size)
                    resetPage()
                  }}
                  size="sm"
                />
              </HStack>
            </VStack>
          </LayoutContent>
        }
      />

      <AtomDetailDrawer
        atomId={selectedAtom}
        onClose={() => setSelectedAtom(null)}
        onEdit={openEditEditor}
      />

      <AtomEditorDrawer
        isOpen={editorOpen}
        atomId={editingAtomId}
        suggestedSequence={suggestedSequence}
        onClose={() => {
          setEditorOpen(false)
          setEditingAtomId(null)
        }}
        onSaved={handleSaved}
      />
    </>
  )
}
