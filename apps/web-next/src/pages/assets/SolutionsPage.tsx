import {
  Banner,
  Button,
  Card,
  Grid,
  Heading,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutHeader,
  Spinner,
  Text,
  VStack,
} from '@astryxdesign/core'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { ArrowPathIcon, PlusIcon } from '@heroicons/react/24/outline'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  getIndustrySolution,
  listIndustrySolutions,
  listModuleVariants,
  listProcesses,
  listRules,
} from '../../api/client'
import { BindModuleDialog } from './BindModuleDialog'
import { CreateSolutionDialog } from './CreateSolutionDialog'
import { SolutionDetailOverview } from './SolutionDetailOverview'
import { SolutionListPanel } from './SolutionListPanel'
import { SolutionModulesTab } from './SolutionModulesTab'
import { SolutionRulesFlowsTab } from './SolutionRulesFlowsTab'
import { type SolutionDetailTab, solutionStyles } from './solutionsShared'
import { useCreateSolutionDialog } from './useCreateSolutionDialog'
import { useSolutionMutations } from './useSolutionMutations'

export function SolutionsPage() {
  const [keyword, setKeyword] = useState('')
  const [industryFilter, setIndustryFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [selectedSolutionId, setSelectedSolutionId] = useState<string | null>(
    null,
  )
  const [detailTab, setDetailTab] = useState<SolutionDetailTab>('modules')
  const [expandedModules, setExpandedModules] = useState<
    Record<string, boolean>
  >({})
  const [notice, setNotice] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  // Bind module variant dialog state
  const [bindOpen, setBindOpen] = useState(false)
  const [bindVariantId, setBindVariantId] = useState('')

  const solutionsQuery = useQuery({
    queryKey: ['industry-solutions'],
    queryFn: () => listIndustrySolutions(),
  })

  const moduleVariantsQuery = useQuery({
    queryKey: ['module-variants'],
    queryFn: () => listModuleVariants(),
    enabled: bindOpen,
  })

  const rulesQuery = useQuery({
    queryKey: ['rules', 'for-solutions'],
    queryFn: () => listRules(),
    staleTime: 30_000,
  })

  const processesQuery = useQuery({
    queryKey: ['processes', 'for-solutions'],
    queryFn: () => listProcesses(),
    staleTime: 30_000,
  })

  const solutions = useMemo(
    () => solutionsQuery.data ?? [],
    [solutionsQuery.data],
  )

  const createDialog = useCreateSolutionDialog({
    solutionCount: solutions.length,
    onCreated: setSelectedSolutionId,
    setDetailTab,
    setNotice,
    setActionError,
  })

  const activeCount = useMemo(
    () => solutions.filter((item) => item.status === 'active').length,
    [solutions],
  )

  const industryOptions = useMemo(() => {
    const names = Array.from(
      new Set(solutions.map((item) => item.industry_name).filter(Boolean)),
    )
    return [
      { value: 'all', label: '全部行业' },
      ...names.map((name) => ({ value: name, label: name })),
    ]
  }, [solutions])

  const filteredSolutions = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return solutions.filter((item) => {
      if (industryFilter !== 'all' && item.industry_name !== industryFilter)
        return false
      if (statusFilter !== 'all' && item.status !== statusFilter) return false
      if (!kw) return true
      return (
        item.code.toLowerCase().includes(kw) ||
        item.name.toLowerCase().includes(kw) ||
        item.industry_name.toLowerCase().includes(kw) ||
        (item.description ?? '').toLowerCase().includes(kw)
      )
    })
  }, [solutions, keyword, industryFilter, statusFilter])

  const activeSolutionId =
    selectedSolutionId && solutions.some((s) => s.id === selectedSolutionId)
      ? selectedSolutionId
      : (filteredSolutions[0]?.id ?? null)

  const detailQuery = useQuery({
    queryKey: ['industry-solution', activeSolutionId],
    queryFn: () => getIndustrySolution(activeSolutionId as string),
    enabled: Boolean(activeSolutionId),
  })

  const {
    deleteSolutionMutation,
    bindMutation,
    unbindMutation,
    toggleAtomMutation,
    updateRuleFlowMutation,
  } = useSolutionMutations({
    activeSolutionId,
    boundModuleCount: detailQuery.data?.modules.length ?? 0,
    selectedSolutionId,
    setSelectedSolutionId,
    setBindOpen,
    setBindVariantId,
    setNotice,
    setActionError,
  })

  const isModuleExpanded = (moduleVariantId: string) =>
    expandedModules[moduleVariantId] ?? true

  const toggleModuleExpanded = (moduleVariantId: string) => {
    setExpandedModules((prev) => ({
      ...prev,
      [moduleVariantId]: !(prev[moduleVariantId] ?? true),
    }))
  }

  const detail = detailQuery.data
  const boundVariantIds = useMemo(
    () => new Set((detail?.modules ?? []).map((m) => m.module_variant_id)),
    [detail],
  )
  const availableVariants = useMemo(
    () =>
      (moduleVariantsQuery.data ?? []).filter(
        (v) => !boundVariantIds.has(v.id),
      ),
    [moduleVariantsQuery.data, boundVariantIds],
  )

  const boundRuleFlowCount =
    (detail?.rule_ids?.length ?? 0) + (detail?.flow_ids?.length ?? 0)

  return (
    <Layout
      header={
        <LayoutHeader padding={4}>
          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={3}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Heading level={2}>行业方案库</Heading>
              <Text type="supporting" hasTabularNumbers>
                {`共 ${solutions.length} 套 · 已启用 ${activeCount} 套`}
              </Text>
            </HStack>
            <HStack gap={2} vAlign="center">
              <Button
                label="刷新"
                variant="ghost"
                size="sm"
                icon={<Icon icon={ArrowPathIcon} size="sm" />}
                onClick={() => {
                  void solutionsQuery.refetch()
                  void detailQuery.refetch()
                }}
              />
              <Button
                label="新建行业方案"
                variant="primary"
                size="sm"
                icon={<Icon icon={PlusIcon} size="sm" />}
                onClick={createDialog.openCreateDialog}
              />
            </HStack>
          </HStack>
        </LayoutHeader>
      }
      content={
        <LayoutContent padding={4}>
          <VStack gap={3}>
            {notice && (
              <Banner
                status="success"
                title={notice}
                onDismiss={() => setNotice(null)}
              />
            )}
            {actionError && (
              <Banner
                status="error"
                title="操作失败"
                description={actionError}
                onDismiss={() => setActionError(null)}
              />
            )}
            {solutionsQuery.isError && (
              <Banner
                status="error"
                title="行业方案库加载失败"
                description={
                  solutionsQuery.error instanceof Error
                    ? solutionsQuery.error.message
                    : '请稍后重试'
                }
              />
            )}

            {/* 主体左右分栏工作台：左方案目录 + 右选中方案工作区 */}
            <Grid gap={4} xstyle={solutionStyles.workspaceGrid}>
              {/* 左栏：方案目录 */}
              <SolutionListPanel
                keyword={keyword}
                setKeyword={setKeyword}
                industryFilter={industryFilter}
                setIndustryFilter={setIndustryFilter}
                statusFilter={statusFilter}
                setStatusFilter={setStatusFilter}
                industryOptions={industryOptions}
                solutionsQuery={solutionsQuery}
                filteredSolutions={filteredSolutions}
                solutionCount={solutions.length}
                activeSolutionId={activeSolutionId}
                setSelectedSolutionId={setSelectedSolutionId}
              />

              {/* 右栏：选中方案工作区 */}
              {!activeSolutionId ? (
                <Card padding={4}>
                  <EmptyState
                    title="请选择左侧行业方案"
                    description="从左侧选择方案查看配置"
                  />
                </Card>
              ) : (
                <Card padding={4}>
                  {detailQuery.isPending ? (
                    <HStack hAlign="center" padding={6}>
                      <Spinner label="正在加载方案装配详情…" />
                    </HStack>
                  ) : detailQuery.isError ? (
                    <Banner
                      status="error"
                      title="方案详情读取失败"
                      description={
                        detailQuery.error instanceof Error
                          ? detailQuery.error.message
                          : '请稍后重试'
                      }
                    />
                  ) : detail ? (
                    <VStack gap={4}>
                      <SolutionDetailOverview
                        detail={detail}
                        detailTab={detailTab}
                        setDetailTab={setDetailTab}
                        boundRuleFlowCount={boundRuleFlowCount}
                        deleteSolutionMutation={deleteSolutionMutation}
                      />

                      {/* Tab 1：装配模块与功能裁剪 */}
                      {detailTab === 'modules' && (
                        <SolutionModulesTab
                          detail={detail}
                          setBindVariantId={setBindVariantId}
                          setActionError={setActionError}
                          setBindOpen={setBindOpen}
                          isModuleExpanded={isModuleExpanded}
                          toggleModuleExpanded={toggleModuleExpanded}
                          unbindMutation={unbindMutation}
                          toggleAtomMutation={toggleAtomMutation}
                        />
                      )}

                      {/* Tab 2：关联规则（RL）与流程（FL） */}
                      {detailTab === 'rules_flows' && (
                        <SolutionRulesFlowsTab
                          detail={detail}
                          rulesQuery={rulesQuery}
                          processesQuery={processesQuery}
                          updateRuleFlowMutation={updateRuleFlowMutation}
                        />
                      )}
                    </VStack>
                  ) : null}
                </Card>
              )}
            </Grid>
          </VStack>

          {/* 新建行业方案弹窗 */}
          <CreateSolutionDialog {...createDialog} />

          {/* 装配模块变体弹窗 */}
          <BindModuleDialog
            bindOpen={bindOpen}
            setBindOpen={setBindOpen}
            bindVariantId={bindVariantId}
            setBindVariantId={setBindVariantId}
            moduleVariantsQuery={moduleVariantsQuery}
            availableVariants={availableVariants}
            bindMutation={bindMutation}
          />
        </LayoutContent>
      }
    />
  )
}
