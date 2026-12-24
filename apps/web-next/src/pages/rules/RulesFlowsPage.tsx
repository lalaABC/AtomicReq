import {
  Button,
  Card,
  Grid,
  Heading,
  HStack,
  Layout,
  LayoutContent,
  LayoutHeader,
  Tab,
  TabList,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useState } from 'react'
import { FlowDetailPanel } from './FlowDetailPanel'
import { FlowFormDialog } from './FlowFormDialog'
import { RuleDetailPanel } from './RuleDetailPanel'
import { RuleFormDialog } from './RuleFormDialog'
import { RulesFlowsListPanel } from './RulesFlowsListPanel'
import { type ActiveTab, rulesStyles } from './ruleFlowsShared'
import { useFlowForm } from './useFlowForm'
import { useRuleForm } from './useRuleForm'
import { useRulesFlowsData } from './useRulesFlowsData'

export function RulesFlowsPage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('rules')
  const [keyword, setKeyword] = useState('')
  const [notice, setNotice] = useState<string | null>(null)

  const [selectedRuleId, setSelectedRuleId] = useState<string | null>(null)
  const [selectedProcessId, setSelectedProcessId] = useState<string | null>(
    null,
  )

  const {
    rulesQuery,
    processesQuery,
    solutions,
    solutionsByRuleId,
    solutionsByFlowId,
    filteredRules,
    filteredProcesses,
    activeRule,
    activeRuleParamRows,
    activeProcess,
    processDetailQuery,
    activeProcessDetail,
  } = useRulesFlowsData({
    activeTab,
    keyword,
    selectedRuleId,
    selectedProcessId,
  })

  const ruleForm = useRuleForm({
    rules: rulesQuery.data ?? [],
    solutions,
    solutionsByRuleId,
    setSelectedRuleId,
    setNotice,
  })
  const flowForm = useFlowForm({
    processes: processesQuery.data ?? [],
    solutions,
    solutionsByFlowId,
    setSelectedProcessId,
    setNotice,
  })
  const { openCreateRule } = ruleForm
  const { openCreateFlow } = flowForm

  return (
    <Layout height="fill">
      {/* 顶栏清爽 1 行：标题 + 双 Tab + AI 对话新增主按钮 */}
      <LayoutHeader hasDivider>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={3}>
          <HStack gap={4} vAlign="center" wrap="wrap">
            <Heading level={2}>规则与流程库</Heading>
            <TabList
              value={activeTab}
              onChange={(value) => setActiveTab(value as ActiveTab)}
              size="sm"
            >
              <Tab
                value="rules"
                label="通用业务规则（RL）"
                endContent={
                  <Text type="supporting" hasTabularNumbers>
                    {rulesQuery.data?.length ?? '—'}
                  </Text>
                }
              />
              <Tab
                value="flows"
                label="通用业务流程（FL）"
                endContent={
                  <Text type="supporting" hasTabularNumbers>
                    {processesQuery.data?.length ?? '—'}
                  </Text>
                }
              />
            </TabList>
          </HStack>

          <Button
            label={
              activeTab === 'rules' ? '+ AI 对话新增规则' : '+ AI 对话新增流程'
            }
            size="sm"
            variant="primary"
            onClick={activeTab === 'rules' ? openCreateRule : openCreateFlow}
          />
        </HStack>
      </LayoutHeader>

      <LayoutContent padding={4}>
        <VStack gap={3}>
          {notice && (
            <Banner
              status="success"
              title="操作完成"
              description={notice}
              onDismiss={() => setNotice(null)}
            />
          )}

          {/* 主体左右分栏主从工作台 */}
          <Grid gap={3} xstyle={rulesStyles.workbenchGrid}>
            {/* 左栏：紧凑搜索与可滚动规则/流程列表 */}
            <RulesFlowsListPanel
              activeTab={activeTab}
              keyword={keyword}
              setKeyword={setKeyword}
              rulesQuery={rulesQuery}
              processesQuery={processesQuery}
              filteredRules={filteredRules}
              filteredProcesses={filteredProcesses}
              activeRule={activeRule}
              activeProcess={activeProcess}
              setSelectedRuleId={setSelectedRuleId}
              setSelectedProcessId={setSelectedProcessId}
            />
            <Card padding={4}>
              {activeTab === 'rules' ? (
                <RuleDetailPanel
                  activeRule={activeRule}
                  activeRuleParamRows={activeRuleParamRows}
                  solutionsByRuleId={solutionsByRuleId}
                  openEditRule={ruleForm.openEditRule}
                  openCreateRule={openCreateRule}
                />
              ) : (
                <FlowDetailPanel
                  activeProcess={activeProcess}
                  activeProcessDetail={activeProcessDetail}
                  processDetailQuery={processDetailQuery}
                  solutionsByFlowId={solutionsByFlowId}
                  openEditFlow={flowForm.openEditFlow}
                  openCreateFlow={openCreateFlow}
                />
              )}
            </Card>
          </Grid>
        </VStack>
      </LayoutContent>
      <RuleFormDialog form={ruleForm} solutions={solutions} />
      <FlowFormDialog form={flowForm} solutions={solutions} />
    </Layout>
  )
}
