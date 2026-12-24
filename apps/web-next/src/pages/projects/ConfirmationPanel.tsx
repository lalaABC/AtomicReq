import {
  Badge,
  Button,
  Card,
  HStack,
  StatusDot,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  type Ref,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { type ProjectDetail, request } from '../../api/client'
import { useConfirmationState } from '../../api/confirmation'
import { ListRow, ListRows } from '../../shared/ui'
import { refreshConfirmationViews } from './scope/confirmationCache'

function buildWechatScript(question: string): string {
  return `老板您好，为了给您更准确地出方案和排期，方便确认一个小问题吗？\n${question}\n（如果不确定也没关系，我们可以先按行业常规做法给您配好方案。）`
}

export function ConfirmationPanel({
  project,
  compact = false,
  locateRef,
}: {
  project: ProjectDetail
  compact?: boolean
  locateRef?: Ref<() => void>
}) {
  const cache = useQueryClient()
  const path = `/projects/${project.id}/confirmation-questions`
  const list = useConfirmationState(project.id)
  const questions = list.data?.questions ?? []
  const fromHome =
    new URLSearchParams(window.location.hash.split('?')[1]).get('focus') ===
    'question'
  const [expanded, setExpanded] = useState(!compact || fromHome)
  const [showAll, setShowAll] = useState(false)
  const firstInput = useRef<HTMLInputElement>(null)
  const needsFocus = useRef(fromHome)
  const first = list.data?.first_unresolved
  const locateFirst = () => {
    if (firstInput.current) firstInput.current.focus()
    else {
      needsFocus.current = true
      setExpanded(true)
    }
  }
  useImperativeHandle(locateRef, () => locateFirst)
  // biome-ignore lint/correctness/useExhaustiveDependencies: effect 只读 ref，expanded/first 是故意的事件触发器（输入框可能刚挂载后重试聚焦），删掉会改变副作用时机
  useLayoutEffect(() => {
    if (needsFocus.current && firstInput.current) {
      firstInput.current.focus()
      needsFocus.current = false
    }
  }, [expanded, first])
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: ({
      key,
      answer,
      required,
    }: {
      key: string
      answer?: string
      required?: boolean
    }) =>
      request(`${path}/${key}`, {
        method: 'PATCH',
        body: JSON.stringify({
          ...(answer !== undefined ? { answer } : {}),
          ...(required !== undefined ? { required } : {}),
        }),
      }),
    onSuccess: async (_, { key }) => {
      await refreshConfirmationViews(cache, project.id)
      setAnswers((previous) => {
        const next = { ...previous }
        delete next[key]
        return next
      })
    },
  })

  const resolveAllDefaults = useMutation({
    mutationFn: (keepLatest: number) =>
      request<{ resolved_count: number; remaining_required: number }>(
        `${path}/resolve-defaults?keep_latest=${keepLatest}`,
        { method: 'POST' },
      ),
    onSuccess: async (res) => {
      await refreshConfirmationViews(cache, project.id)
      setNotice(
        res.remaining_required > 0
          ? `已将 ${res.resolved_count} 条细节问题按行业常规默认收起，仅保留最新 ${res.remaining_required} 条关键确认项。`
          : `已将 ${res.resolved_count} 条待确认问题全部按行业常规默认处理，现在可直接推进方案与评审。`,
      )
    },
  })

  if (list.isError)
    return (
      <Banner
        status="error"
        title="客户确认话术读取失败"
        description={list.error.message}
      />
    )
  if (list.data && list.data.confirmation_evidence !== 'recorded')
    return (
      <Banner
        status="warning"
        title="此历史版本的必答确认状态未知"
        description={`当前项目有 ${list.data.live_unresolved_count ?? 0} 个未答必答题。${list.data.recovery_action === 'reopen_revision' ? '可从批准版本开启修订补核。' : '评审人可退回修订补核。'}`}
      />
    )
  if (!questions.length) return null

  const openRequired = questions.filter((item) => item.required && !item.answer)
  const prioritized = [
    ...openRequired.slice().reverse(),
    ...questions.filter((item) => !item.required || Boolean(item.answer)),
  ]
  const visibleItems = showAll ? prioritized : prioritized.slice(0, 3)
  const hiddenCount = Math.max(0, prioritized.length - visibleItems.length)
  const editable = !project.revision_locked && project.can_confirm_questions

  const copyScript = async (key: string, question: string) => {
    try {
      await navigator.clipboard.writeText(buildWechatScript(question))
      setCopiedKey(key)
      setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current))
      }, 2000)
    } catch {
      setNotice('浏览器未授予剪贴板权限，请手动复制问题文本。')
    }
  }

  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold">
              客户关键确认话术
            </Text>
            {openRequired.length > 0 ? (
              <Badge
                variant="warning"
                label={`待确认 ${openRequired.length} 项`}
              />
            ) : (
              <HStack gap={1} vAlign="center">
                <StatusDot variant="success" label="已全部落定" />
                <Text type="supporting">已全部落定</Text>
              </HStack>
            )}
            {openRequired.length > 3 && (
              <Text type="supporting">默认只看最重要的 3 项</Text>
            )}
          </HStack>
          <HStack gap={2} wrap="wrap" vAlign="center">
            {editable && openRequired.length > 3 && (
              <Button
                label="仅留 3 项，其余按常规默认"
                size="sm"
                variant="secondary"
                isLoading={resolveAllDefaults.isPending}
                onClick={() => resolveAllDefaults.mutate(3)}
              />
            )}
            {editable && openRequired.length > 0 && (
              <MoreMenu
                label="批量处理话术卡"
                size="sm"
                placement="below"
                alignment="end"
                items={[
                  {
                    id: 'resolve-all-default',
                    label: '全部按常规默认收起',
                    isDisabled: resolveAllDefaults.isPending,
                    onClick: () => resolveAllDefaults.mutate(0),
                  },
                ]}
              />
            )}
            {compact && (
              <Button
                label={expanded ? '收起话术卡' : '展开话术卡'}
                size="sm"
                variant="ghost"
                onClick={() => setExpanded(!expanded)}
              />
            )}
          </HStack>
        </HStack>

        {notice && <Banner status="success" title={notice} />}

        {expanded && (
          <VStack gap={3}>
            <ListRows>
              {visibleItems.map((item, idx) => {
                const key = `${item.run_id}/${item.index}`
                const value = answers[key] ?? item.answer ?? ''
                const isResolved = Boolean(item.answer) || !item.required
                return (
                  <ListRow key={key} gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      {isResolved ? (
                        <HStack gap={1} vAlign="center">
                          <StatusDot variant="success" label="已落定" />
                          <Text type="supporting">已落定</Text>
                        </HStack>
                      ) : (
                        <Badge
                          variant="warning"
                          label={`关键确认 ${idx + 1}`}
                        />
                      )}
                      <Button
                        label={
                          copiedKey === key ? '已复制微信话术' : '复制微信话术'
                        }
                        size="sm"
                        variant="secondary"
                        onClick={() => void copyScript(key, item.question)}
                      />
                    </HStack>
                    <Text type="body" weight="semibold">
                      {item.question}
                    </Text>

                    {!editable ? (
                      <Text type="supporting">
                        {item.answer || '已按行业常规默认处理'}
                      </Text>
                    ) : (
                      <VStack gap={2}>
                        <HStack gap={2} wrap="wrap">
                          <Button
                            label="按常规默认做"
                            size="sm"
                            variant="secondary"
                            isDisabled={save.isPending}
                            onClick={() =>
                              save.mutate({
                                key,
                                answer: '已按行业常规默认做法处理',
                                required: false,
                              })
                            }
                          />
                          <Button
                            label="需要，客户已确认"
                            size="sm"
                            variant="secondary"
                            isDisabled={save.isPending}
                            onClick={() =>
                              save.mutate({
                                key,
                                answer: '客户确认需要此功能',
                                required: false,
                              })
                            }
                          />
                          <Button
                            label="暂不需要"
                            size="sm"
                            variant="secondary"
                            isDisabled={save.isPending}
                            onClick={() =>
                              save.mutate({
                                key,
                                answer: '客户确认本期暂不需要',
                                required: false,
                              })
                            }
                          />
                        </HStack>
                        <HStack gap={2} vAlign="end" wrap="wrap">
                          <TextInput
                            ref={
                              first &&
                              item.run_id === first.run_id &&
                              item.index === first.index
                                ? firstInput
                                : undefined
                            }
                            label="或直接粘贴客户微信回复"
                            value={value}
                            placeholder="客户怎么说就怎么贴，例如：只要微信小程序，不用电脑后台"
                            onChange={(answer) =>
                              setAnswers({ ...answers, [key]: answer })
                            }
                          />
                          <Button
                            label="保存回复"
                            size="sm"
                            variant="primary"
                            isDisabled={
                              save.isPending ||
                              !value.trim() ||
                              value.trim() === (item.answer || '')
                            }
                            onClick={() =>
                              save.mutate({
                                key,
                                answer: value.trim(),
                                required: false,
                              })
                            }
                          />
                        </HStack>
                      </VStack>
                    )}
                  </ListRow>
                )
              })}
            </ListRows>

            {hiddenCount > 0 && (
              <>
                <Divider />
                <HStack hAlign="center">
                  <Button
                    label={`查看其余 ${hiddenCount} 条历史问题`}
                    size="sm"
                    variant="ghost"
                    onClick={() => setShowAll(true)}
                  />
                </HStack>
              </>
            )}
            {showAll && prioritized.length > 3 && (
              <HStack hAlign="center">
                <Button
                  label="只看前 3 条关键项"
                  size="sm"
                  variant="secondary"
                  onClick={() => setShowAll(false)}
                />
              </HStack>
            )}
          </VStack>
        )}

        {(save.isError || resolveAllDefaults.isError) && (
          <Banner
            status="error"
            title="保存确认状态失败"
            description={
              (save.error ?? resolveAllDefaults.error)?.message ?? '请稍后重试'
            }
          />
        )}
      </VStack>
    </Card>
  )
}
