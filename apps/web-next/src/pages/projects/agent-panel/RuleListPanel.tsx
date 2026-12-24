import {
  Button,
  Card,
  HStack,
  Spinner,
  StatusDot,
  Text,
  TextArea,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Token } from '@astryxdesign/core/Token'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import { listRules, type UserInfo } from '../../../api/client'
import { canViewAssets } from '../../../auth/permissions'
import type { CustomRuleItem } from './constants'
import {
  formatRuleDefaultParams,
  type MountedProjectRule,
  matchesProjectKeywords,
  ruleSeverityMeta,
} from './helpers'

export function RuleListPanel({
  customRules,
  mountedProjectRules,
  ruleCount,
  projectMatchKeywords,
  sending,
  locked,
  onRemoveCustomRule,
  onSaveCustomRule,
  onSubmitRule,
  onFillPrompt,
  readOnly = false,
  ruleName,
  onRuleNameChange,
  ruleStatement,
  onRuleStatementChange,
}: {
  customRules: CustomRuleItem[]
  mountedProjectRules: MountedProjectRule[]
  ruleCount: number
  projectMatchKeywords: string[]
  sending: boolean
  locked: boolean
  onRemoveCustomRule: (id: string) => void
  onSaveCustomRule: (rule: CustomRuleItem, andSubmit: boolean) => void
  onSubmitRule: (rule: CustomRuleItem) => void
  onFillPrompt: (snippet: string) => void
  /** 对客演示：只读浏览，隐藏 AI 挂载与新建规则表单。 */
  readOnly?: boolean
  ruleName: string
  onRuleNameChange: (value: string) => void
  ruleStatement: string
  onRuleStatementChange: (value: string) => void
}) {
  const queryClient = useQueryClient()
  const sessionUser = queryClient.getQueryData<UserInfo>(['session'])
  const allowAssets = canViewAssets(sessionUser)
  const rulesQuery = useQuery({
    queryKey: ['agent-rules'],
    queryFn: () => listRules(),
    enabled: allowAssets,
  })

  const sortedLibraryRules = useMemo(() => {
    const items = rulesQuery.data ?? []
    return items
      .map((item) => {
        const haystack = [
          item.code,
          item.name,
          item.statement,
          item.description,
        ]
          .filter(Boolean)
          .join(' ')
        const matched = matchesProjectKeywords(haystack, projectMatchKeywords)
        return { item, matched }
      })
      .sort((a, b) => Number(b.matched) - Number(a.matched))
  }, [rulesQuery.data, projectMatchKeywords])

  const handleSaveCustomRule = (andSubmit: boolean) => {
    const name = ruleName.trim()
    const statement = ruleStatement.trim()
    if (!name || !statement) return
    const newItem: CustomRuleItem = {
      id: `custom-rule-${Date.now()}`,
      name,
      statement,
    }
    onSaveCustomRule(newItem, andSubmit)
    onRuleNameChange('')
    onRuleStatementChange('')
  }

  // 演示态不展示会话规则草稿（尚未纳入方案），计数与空态只按已挂载规则算
  const visibleRuleCount = readOnly ? mountedProjectRules.length : ruleCount

  return (
    <VStack gap={4}>
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="body" weight="semibold">
            本项目已挂载规则与约束
          </Text>
          <Text type="supporting" hasTabularNumbers>
            共 {visibleRuleCount} 条
          </Text>
        </HStack>
        {visibleRuleCount === 0 ? (
          <EmptyState
            title="暂无已挂载项目规则"
            description="自动汇总功能清单中的规则与权限边界。"
          />
        ) : (
          <VStack gap={2}>
            {!readOnly &&
              customRules.map((rule) => (
                <Card key={rule.id} padding={3} variant="muted">
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      <HStack gap={1} vAlign="center" wrap="wrap">
                        <Text type="body" weight="semibold">
                          {rule.name}
                        </Text>
                        <Token size="sm" label="会话记录" />
                      </HStack>
                      <HStack gap={1} vAlign="center" wrap="wrap">
                        <Button
                          label="发给 AI 纳入方案"
                          size="sm"
                          variant="secondary"
                          isDisabled={sending || locked}
                          onClick={() => onSubmitRule(rule)}
                        />
                        <Button
                          label="移除"
                          size="sm"
                          variant="ghost"
                          onClick={() => onRemoveCustomRule(rule.id)}
                        />
                      </HStack>
                    </HStack>
                    <Text type="body">{rule.statement}</Text>
                  </VStack>
                </Card>
              ))}
            {mountedProjectRules.map((rule) => (
              <Card key={rule.id} padding={3} variant="muted">
                <VStack gap={1}>
                  <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                    <HStack gap={1} vAlign="center" wrap="wrap">
                      <Text type="body" weight="semibold">
                        {rule.title}
                      </Text>
                      <HStack gap={1} vAlign="center">
                        <StatusDot
                          variant={
                            rule.statusLabel === '草稿' ? 'neutral' : 'success'
                          }
                          label={rule.statusLabel}
                        />
                        <Text type="supporting">{rule.statusLabel}</Text>
                      </HStack>
                      <Token size="sm" label={rule.sourceLabel} />
                    </HStack>
                    <Text type="supporting">关联功能：{rule.reqName}</Text>
                  </HStack>
                  <Text type="body">{rule.content}</Text>
                </VStack>
              </Card>
            ))}
          </VStack>
        )}
      </VStack>

      <Divider />

      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="body" weight="semibold">
            公司标准规则库参考
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {sortedLibraryRules.length} 条标准规则
          </Text>
        </HStack>
        {rulesQuery.isPending ? (
          <HStack hAlign="center" padding={3}>
            <Spinner label="正在读取公司标准规则库…" />
          </HStack>
        ) : rulesQuery.isError ? (
          <Banner
            status="error"
            title="标准规则库读取失败"
            description={
              rulesQuery.error instanceof Error
                ? rulesQuery.error.message
                : '请稍后重试'
            }
          />
        ) : sortedLibraryRules.length === 0 ? (
          <EmptyState
            title="标准规则库暂无可用规则"
            description="可在下方新增项目专属规则。"
          />
        ) : (
          <VStack gap={2}>
            {sortedLibraryRules.slice(0, 12).map(({ item, matched }) => {
              const sev = ruleSeverityMeta(item.severity)
              const paramsText = formatRuleDefaultParams(item.default_params)
              return (
                <Card key={item.id} padding={3} variant="muted">
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      <HStack gap={1} vAlign="center" wrap="wrap">
                        <Token size="sm" label={item.code} />
                        <Text type="body" weight="semibold">
                          {item.name}
                        </Text>
                        <Token size="sm" label={sev.label} />
                        {matched && (
                          <HStack gap={1} vAlign="center">
                            <StatusDot variant="success" label="推荐匹配" />
                            <Text type="supporting">推荐匹配</Text>
                          </HStack>
                        )}
                      </HStack>
                      {!readOnly && (
                        <Button
                          label="填入对话让 AI 挂载"
                          size="sm"
                          variant="secondary"
                          isDisabled={sending || locked}
                          onClick={() =>
                            onFillPrompt(
                              `请在本项目中挂载公司标准规则 [${item.code}] ${item.name}${item.statement ? `（${item.statement}）` : ''}，并关联对应功能。`,
                            )
                          }
                        />
                      )}
                    </HStack>
                    {item.statement && (
                      <Text type="body">{item.statement}</Text>
                    )}
                    {paramsText && (
                      <Text type="supporting">默认参数：{paramsText}</Text>
                    )}
                  </VStack>
                </Card>
              )
            })}
          </VStack>
        )}
      </VStack>

      {!readOnly && (
        <>
          <Divider />

          <Card padding={3} variant="muted">
            <VStack gap={3}>
              <Text type="body" weight="semibold">
                快捷新增项目规则
              </Text>
              <TextInput
                label="规则名称"
                size="sm"
                value={ruleName}
                onChange={onRuleNameChange}
                placeholder="例如：高额采购总经理会签规则"
              />
              <TextArea
                label="WHEN / THEN 规则说明"
                value={ruleStatement}
                onChange={onRuleStatementChange}
                rows={2}
                placeholder="例如：WHEN 单笔金额超 5 万元 THEN 须总经理会签，超时 24 小时自动催办升级"
              />
              <HStack hAlign="end" gap={2} wrap="wrap">
                <Button
                  label="记入会话规则清单"
                  size="sm"
                  variant="secondary"
                  isDisabled={!ruleName.trim() || !ruleStatement.trim()}
                  onClick={() => handleSaveCustomRule(false)}
                />
                <Button
                  label="一键发给 AI 补充进方案"
                  size="sm"
                  variant="primary"
                  isDisabled={
                    !ruleName.trim() ||
                    !ruleStatement.trim() ||
                    sending ||
                    locked
                  }
                  onClick={() => handleSaveCustomRule(true)}
                />
              </HStack>
            </VStack>
          </Card>
        </>
      )}
    </VStack>
  )
}
