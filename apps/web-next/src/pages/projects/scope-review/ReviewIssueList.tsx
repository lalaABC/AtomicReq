import {
  Badge,
  Button,
  HStack,
  Icon,
  StackItem,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { Divider } from '@astryxdesign/core/Divider'
import { CheckCircleIcon } from '@heroicons/react/24/solid'
import { useEffect, useMemo, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import type { ClosureIssue } from '../../../api/closureReview'
import { AcceptanceIssueWorkbench } from './AcceptanceIssueWorkbench'
import {
  closureIssueKey,
  closureSeverityPresentation,
  resolveIssueRequirements,
} from './closureSignals'
import { ReviewRequirementFix } from './ReviewRequirementFix'
import { isAcceptanceIssue } from './scopeClarification'
import { closureStyles } from './styles'

type IssueEntry = {
  key: string
  issue: ClosureIssue
  index: number
}

type Props = {
  issues: ClosureIssue[]
  project: ProjectDetail
  busy: boolean
  fixedKeys: ReadonlySet<string>
  onIssueFixed: (issueKey: string) => void
  onShowQuestions?: () => void
  onLocateRequirement: (id: string) => void
  /** 「标为本期不做 / 豁免此项」：写入已知悉豁免记忆，后续复审不再报。 */
  onWaive?: (issue: ClosureIssue, issueKey: string) => void
  waivePending?: boolean
}

function IssueCard({
  entry,
  project,
  busy,
  isFixed,
  isActive,
  onSelect,
  onIssueFixed,
  onShowQuestions,
  onLocateRequirement,
  onWaive,
  waivePending,
}: {
  entry: IssueEntry
  project: ProjectDetail
  busy: boolean
  isFixed: boolean
  isActive: boolean
  onSelect: () => void
  onIssueFixed: (issueKey: string) => void
  onShowQuestions?: () => void
  onLocateRequirement: (id: string) => void
  onWaive?: (issue: ClosureIssue, issueKey: string) => void
  waivePending?: boolean
}) {
  const { issue, key } = entry
  const severity = closureSeverityPresentation(issue.severity)
  const { valid } = resolveIssueRequirements(issue, project.requirements)

  if (!isActive) {
    return (
      <HStack
        hAlign="between"
        vAlign="center"
        gap={2}
        wrap="wrap"
        xstyle={
          isFixed
            ? closureStyles.fixedIssueCard
            : closureStyles.compactIssueCard
        }
      >
        <HStack
          gap={2}
          vAlign="center"
          wrap="wrap"
          style={{ flex: 1, minWidth: 0 }}
        >
          {isFixed ? (
            <Icon icon={CheckCircleIcon} size="sm" color="success" />
          ) : (
            <StatusDot
              variant={
                issue.severity === 'blocker'
                  ? 'error'
                  : issue.severity === 'clarify'
                    ? 'warning'
                    : 'neutral'
              }
              label={severity.label}
            />
          )}
          <Text
            type="body"
            weight={isFixed ? undefined : 'semibold'}
            color={isFixed ? 'secondary' : 'primary'}
            wordBreak="break-word"
          >
            {issue.title}
          </Text>
          {isFixed ? (
            <StackItem style={{ flexShrink: 0 }}>
              <Badge variant="success" label="已补齐" />
            </StackItem>
          ) : (
            <Text type="supporting">
              {valid.length > 0 ? `${valid.length} 条需求` : '项目全局'}
            </Text>
          )}
        </HStack>
        <Button
          label={isFixed ? '查看 / 修改' : '处理此项'}
          size="sm"
          variant={isFixed ? 'ghost' : 'secondary'}
          isDisabled={busy}
          onClick={onSelect}
        />
      </HStack>
    )
  }

  return (
    <VStack gap={3} xstyle={closureStyles.activeIssueCard}>
      <VStack gap={1}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <HStack gap={2} vAlign="center" wrap="wrap">
            <StackItem style={{ flexShrink: 0 }}>
              <Badge variant={severity.variant} label={severity.label} />
            </StackItem>
            {issue.dimension && (
              <Text type="supporting">{issue.dimension}</Text>
            )}
            {isFixed && (
              <StackItem style={{ flexShrink: 0 }}>
                <Badge variant="success" label="已补齐" />
              </StackItem>
            )}
          </HStack>
          <HStack gap={1} vAlign="center">
            {valid.length === 0 && onShowQuestions && (
              <Button
                label="查看客户确认问题"
                size="sm"
                variant="ghost"
                onClick={onShowQuestions}
              />
            )}
            {onWaive && issue.severity !== 'suggestion' && !isFixed && (
              <Button
                label="标为本期不做 / 豁免此项"
                size="sm"
                variant="ghost"
                isLoading={waivePending}
                isDisabled={
                  busy || project.revision_locked || !issue.fingerprint
                }
                onClick={() => onWaive(issue, key)}
                tooltip={
                  project.revision_locked
                    ? '当前修订已锁定，不能豁免'
                    : issue.fingerprint
                      ? '客户已确认接受该缺口：写入已知悉豁免，后续复审不再报'
                      : '这条缺口缺少稳定指纹，请先重新质检'
                }
              />
            )}
          </HStack>
        </HStack>
        <Text type="body" weight="semibold" wordBreak="break-word">
          {issue.title}
        </Text>
        <Text type="supporting" wordBreak="break-word">
          {issue.suggestion || '核对原始证据并补充口径。'}
        </Text>
      </VStack>

      <Divider />

      {isAcceptanceIssue(issue) && valid.length > 0 ? (
        <AcceptanceIssueWorkbench
          project={project}
          requirements={valid}
          busy={busy}
          onLocateRequirement={onLocateRequirement}
          onFixed={() => onIssueFixed(key)}
        />
      ) : (
        <ReviewRequirementFix
          project={project}
          issue={issue}
          busy={busy}
          onLocateRequirement={onLocateRequirement}
          onFixed={() => onIssueFixed(key)}
        />
      )}

      <Collapsible
        defaultIsOpen={false}
        trigger={<Text type="supporting">查看原始证据</Text>}
      >
        <VStack gap={1} paddingBlock={1}>
          <Text type="supporting" wordBreak="break-word">
            {issue.evidence || '报告未提供原始证据。'}
          </Text>
        </VStack>
      </Collapsible>
    </VStack>
  )
}

export function ReviewIssueList({
  issues,
  project,
  busy,
  fixedKeys,
  onIssueFixed,
  onShowQuestions,
  onLocateRequirement,
  onWaive,
  waivePending,
}: Props) {
  const entries = useMemo<IssueEntry[]>(
    () =>
      issues.map((issue, index) => ({
        key: closureIssueKey(issue, index),
        issue,
        index,
      })),
    [issues],
  )
  const blockingEntries = useMemo(
    () => entries.filter((entry) => entry.issue.severity !== 'suggestion'),
    [entries],
  )
  const suggestionEntries = useMemo(
    () => entries.filter((entry) => entry.issue.severity === 'suggestion'),
    [entries],
  )

  const [activeKey, setActiveKey] = useState<string | null>(
    () => blockingEntries[0]?.key ?? suggestionEntries[0]?.key ?? null,
  )

  useEffect(() => {
    const firstPending =
      blockingEntries.find((entry) => !fixedKeys.has(entry.key)) ?? null
    setActiveKey((prev) => {
      if (prev && fixedKeys.has(prev)) {
        return firstPending?.key ?? null
      }
      if (prev && entries.some((entry) => entry.key === prev)) return prev
      return firstPending?.key ?? suggestionEntries[0]?.key ?? null
    })
  }, [blockingEntries, entries, fixedKeys, suggestionEntries])

  const handleFixed = (fixedKey: string) => {
    onIssueFixed(fixedKey)
    const nextPending = blockingEntries.find(
      (entry) => entry.key !== fixedKey && !fixedKeys.has(entry.key),
    )
    setActiveKey(nextPending ? nextPending.key : null)
  }

  return (
    <VStack gap={3}>
      {blockingEntries.length > 0 && (
        <VStack gap={2}>
          {blockingEntries.map((entry) => (
            <IssueCard
              key={entry.key}
              entry={entry}
              project={project}
              busy={busy}
              isFixed={fixedKeys.has(entry.key)}
              isActive={activeKey === entry.key}
              onSelect={() => setActiveKey(entry.key)}
              onIssueFixed={handleFixed}
              onShowQuestions={onShowQuestions}
              onLocateRequirement={onLocateRequirement}
              onWaive={onWaive}
              waivePending={waivePending}
            />
          ))}
        </VStack>
      )}

      {suggestionEntries.length > 0 && (
        <Collapsible
          defaultIsOpen={blockingEntries.length === 0}
          trigger={
            <Text type="supporting" weight="semibold">
              可选优化建议（{suggestionEntries.length} 项，不影响闭环）
            </Text>
          }
        >
          <VStack gap={2} paddingBlock={2}>
            {suggestionEntries.map((entry) => (
              <IssueCard
                key={entry.key}
                entry={entry}
                project={project}
                busy={busy}
                isFixed={fixedKeys.has(entry.key)}
                isActive={activeKey === entry.key}
                onSelect={() => setActiveKey(entry.key)}
                onIssueFixed={handleFixed}
                onShowQuestions={onShowQuestions}
                onLocateRequirement={onLocateRequirement}
                onWaive={onWaive}
                waivePending={waivePending}
              />
            ))}
          </VStack>
        </Collapsible>
      )}
    </VStack>
  )
}
