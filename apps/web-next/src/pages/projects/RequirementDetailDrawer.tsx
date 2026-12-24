import {
  Button,
  Grid,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutFooter,
  StackItem,
  Text,
  TextInput,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import { PlusIcon, XMarkIcon } from '@heroicons/react/24/outline'
import { useMutation } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { updateProjectRequirement } from '../../api/batch1'
import {
  aiEstimateRequirement,
  ESTIMATE_EDIT_PERMISSION,
  type ProjectRequirement,
  useHasPermission,
} from '../../api/client'
import { ListRow, ListRows } from '../../shared/ui'
import { ESTIMATE_ROLES, isEstimatePending } from './projectMeta'
import { RequirementEstimateSection } from './RequirementEstimateSection'
import {
  type AcceptanceDraftItem,
  type AcceptanceField,
  acceptanceExtraKeys,
  buildRequirementPatch,
  createAcceptanceDraft,
  createBlankAcceptanceItem,
  type EstimateDraft,
  estimateToDraft,
  parseHours,
  parseTerminals,
  type RequirementEditDraft,
} from './requirementEdit'
import { useScopeReadiness } from './scope-review/useScopeReadiness'

const SHARED_BACKEND_FACTOR = 1.15

const DEFAULT_TERMINAL_OPTIONS = [
  '微信小程序',
  'PC 管理后台',
  'Web 门户',
  '移动端 APP',
  '数据大屏',
  '后端服务',
]

const PRIORITY_OPTIONS = [
  { value: 'P0', label: 'P0 · 核心必做' },
  { value: 'P1', label: 'P1 · 重要推荐' },
  { value: 'P2', label: 'P2 · 增强可选' },
]

const STATUS_OPTIONS = [
  { value: 'included', label: '本期纳入' },
  { value: 'excluded', label: '暂不纳入' },
]

function applySharedFactor(hours: number): number {
  return Math.round(hours * SHARED_BACKEND_FACTOR * 10) / 10
}

function describeRawAcceptance(value: unknown): string {
  try {
    return JSON.stringify(value) ?? String(value)
  } catch {
    return String(value)
  }
}

function RequirementDetailForm({
  projectId,
  requirement,
  isLocked,
  onClose,
  onSaved,
}: {
  projectId: string
  requirement: ProjectRequirement
  isLocked: boolean
  onClose: () => void
  onSaved: (updatedName: string) => void | Promise<void>
}) {
  const readinessQuery = useScopeReadiness(projectId)
  const closurePassed = Boolean(readinessQuery.data?.closure_passed)
  const [name, setName] = useState(() => requirement.name || '')
  const [description, setDescription] = useState(
    () => requirement.description || '',
  )
  const [selectedTerminals, setSelectedTerminals] = useState<string[]>(() =>
    parseTerminals(requirement.terminal),
  )
  const [priority, setPriority] = useState(() =>
    ['P0', 'P1', 'P2'].includes(requirement.priority)
      ? requirement.priority
      : 'P1',
  )
  const [status, setStatus] = useState(() =>
    requirement.status === 'excluded' ? 'excluded' : 'included',
  )
  const [role, setRole] = useState(() => requirement.role || '')
  const [acceptanceItems, setAcceptanceItems] = useState<AcceptanceDraftItem[]>(
    () => createAcceptanceDraft(requirement.acceptance_overrides),
  )
  const [hoursDraft, setHoursDraft] = useState<EstimateDraft>(() =>
    estimateToDraft(requirement.estimate, ESTIMATE_ROLES),
  )
  const [sharedBackendEnabled, setSharedBackendEnabled] = useState(false)
  const [backendBaseBeforeFactor, setBackendBaseBeforeFactor] = useState<
    string | null
  >(null)
  // 工时只能由 AI 生成或由组长/评审负责人与管理员手工维护。
  const canEditEstimate = useHasPermission(ESTIMATE_EDIT_PERMISSION)
  const estimatePending = isEstimatePending(requirement)

  const terminalOptions = useMemo(() => {
    const merged = [...DEFAULT_TERMINAL_OPTIONS]
    for (const item of selectedTerminals) {
      if (!merged.includes(item)) merged.push(item)
    }
    return merged
  }, [selectedTerminals])

  const totalHours = useMemo(() => {
    return ESTIMATE_ROLES.reduce(
      (sum, role) => sum + parseHours(hoursDraft[role]),
      0,
    )
  }, [hoursDraft])

  const saveMutation = useMutation({
    mutationFn: async () => {
      const draft: RequirementEditDraft = {
        name,
        description,
        priority,
        status,
        role,
        terminals: selectedTerminals,
        acceptance: acceptanceItems,
        estimate: hoursDraft,
      }
      const patch = buildRequirementPatch(requirement, draft, ESTIMATE_ROLES)
      // 没有工时权限就不带 estimate，避免把只改名称的保存打成 403。
      if (!canEditEstimate) delete patch.estimate
      if (Object.keys(patch).length === 0) return null
      await updateProjectRequirement(projectId, requirement.id, patch)
      return patch
    },
    onSuccess: async (patch) => {
      if (patch) {
        await onSaved(patch.name ?? requirement.name ?? '')
      }
      onClose()
    },
  })

  const estimateMutation = useMutation({
    mutationFn: () => aiEstimateRequirement(projectId, requirement.id),
    onSuccess: async (result) => {
      setHoursDraft(estimateToDraft(result.estimate, ESTIMATE_ROLES))
      await onSaved(requirement.name ?? '')
    },
  })

  const toggleTerminal = (option: string) => {
    setSelectedTerminals((prev) =>
      prev.includes(option)
        ? prev.filter((item) => item !== option)
        : [...prev, option],
    )
  }

  const handleToggleSharedBackend = (enabled: boolean) => {
    if (enabled === sharedBackendEnabled) return
    if (enabled) {
      const currentRaw = hoursDraft.backend
      const currentNum = parseHours(currentRaw)
      setBackendBaseBeforeFactor(currentRaw)
      setHoursDraft((prev) => ({
        ...prev,
        backend: String(applySharedFactor(currentNum)),
      }))
      setSharedBackendEnabled(true)
    } else {
      const restored =
        backendBaseBeforeFactor ??
        String(
          Math.round(
            (parseHours(hoursDraft.backend) / SHARED_BACKEND_FACTOR) * 10,
          ) / 10,
        )
      setHoursDraft((prev) => ({
        ...prev,
        backend: restored,
      }))
      setBackendBaseBeforeFactor(null)
      setSharedBackendEnabled(false)
    }
  }

  const addAcceptanceItem = (kind: 'text' | 'structured') => {
    setAcceptanceItems((prev) => [...prev, createBlankAcceptanceItem(kind)])
  }

  const updateAcceptanceText = (index: number, value: string) => {
    setAcceptanceItems((prev) =>
      prev.map((item, idx) =>
        idx === index && item.kind === 'text' ? { ...item, text: value } : item,
      ),
    )
  }

  const updateAcceptanceField = (
    index: number,
    field: AcceptanceField,
    value: string,
  ) => {
    setAcceptanceItems((prev) =>
      prev.map((item, idx) => {
        if (idx !== index || item.kind !== 'structured') return item
        if (field === 'scenario') return { ...item, scenario: value }
        if (field === 'given') return { ...item, given: value }
        if (field === 'when') return { ...item, when: value }
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
        return { ...item, then: value }
      }),
    )
  }

  const removeAcceptanceItem = (index: number) => {
    setAcceptanceItems((prev) => prev.filter((_, idx) => idx !== index))
  }

  return (
    <Layout
      height="fill"
      header={
        <DrawerHeader
          title={`需求详情 · ${requirement.code}`}
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
      }
      content={
        <LayoutContent>
          <VStack gap={4}>
            {isLocked && (
              <Banner
                status="warning"
                title="当前修订已定稿锁版（只读）"
                description="修改需先在「4. 定稿与工时」开启新修订版。"
              />
            )}

            {saveMutation.isError && (
              <Banner
                status="error"
                title="保存需求详情失败"
                description={
                  saveMutation.error instanceof Error
                    ? saveMutation.error.message
                    : '请检查输入后重试。'
                }
              />
            )}

            <HStack gap={2} wrap="wrap" vAlign="center">
              {requirement.origin === 'greenfield' || !requirement.atom_code ? (
                <Token size="sm" label="库外共创项" />
              ) : (
                <Token
                  size="sm"
                  label={`标准功能 ${requirement.atom_code}${requirement.semver ? ` v${requirement.semver}` : ''}`}
                />
              )}
              <Text type="supporting">
                {requirement.module_path || '未归类模块'}
              </Text>
            </HStack>

            <TextInput
              label="功能名称"
              value={name}
              onChange={setName}
              placeholder="请输入项目需求功能名称"
              isDisabled={isLocked}
              isRequired
            />

            <Grid columns={{ minWidth: 170, max: 3 }} gap={3}>
              <Selector
                label="优先级"
                value={priority}
                onChange={setPriority}
                options={PRIORITY_OPTIONS}
                isDisabled={isLocked}
              />
              <Selector
                label="纳入状态"
                value={status}
                onChange={setStatus}
                options={STATUS_OPTIONS}
                isDisabled={isLocked}
              />
              <TextInput
                label="责任角色"
                value={role}
                onChange={setRole}
                placeholder="例如：客服、财务复核人"
                isDisabled={isLocked}
              />
            </Grid>

            <VStack gap={2}>
              <Text type="label" weight="semibold">
                适用业务端（复选）
              </Text>
              <HStack gap={2} wrap="wrap">
                {terminalOptions.map((option) => (
                  <ToggleButton
                    key={option}
                    label={option}
                    size="sm"
                    isDisabled={isLocked}
                    isPressed={selectedTerminals.includes(option)}
                    onPressedChange={() => toggleTerminal(option)}
                  />
                ))}
              </HStack>
            </VStack>

            <TextArea
              label="功能说明"
              value={description}
              onChange={setDescription}
              rows={2}
              isDisabled={isLocked}
              placeholder="补充该需求在本项目中的业务范围与交付边界说明"
            />

            <Divider />

            <VStack gap={2}>
              <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                <VStack gap={1}>
                  <Text type="label" weight="semibold">
                    验收标准（项目级覆盖）
                  </Text>
                  <Text type="supporting">逐条编辑，未修改不覆盖原验收。</Text>
                </VStack>
                <HStack gap={2} wrap="wrap">
                  <Button
                    label="新增结构化条"
                    icon={<Icon icon={PlusIcon} size="sm" />}
                    size="sm"
                    variant="secondary"
                    isDisabled={isLocked}
                    onClick={() => addAcceptanceItem('structured')}
                  />
                  <Button
                    label="新增文本条"
                    size="sm"
                    variant="secondary"
                    isDisabled={isLocked}
                    onClick={() => addAcceptanceItem('text')}
                  />
                </HStack>
              </HStack>

              {acceptanceItems.length === 0 ? (
                <Text type="supporting">
                  暂无项目级验收，保存时继承标准版本。
                </Text>
              ) : (
                <ListRows>
                  {acceptanceItems.map((item, index) => {
                    if (item.kind === 'text') {
                      return (
                        <ListRow key={item.key} gap={1}>
                          <HStack gap={2} vAlign="center">
                            <StackItem size="static">
                              <Text
                                type="supporting"
                                weight="semibold"
                                hasTabularNumbers
                              >
                                {index + 1}.
                              </Text>
                            </StackItem>
                            <StackItem size="fill">
                              <TextInput
                                label={`验收标准 ${index + 1}`}
                                isLabelHidden
                                value={item.text}
                                onChange={(val) =>
                                  updateAcceptanceText(index, val)
                                }
                                placeholder="例如：支持按订单号与状态组合检索，结果在 1 秒内返回"
                                size="sm"
                                width="100%"
                                isDisabled={isLocked}
                              />
                            </StackItem>
                            <Button
                              label="删除"
                              icon={<Icon icon={XMarkIcon} size="sm" />}
                              variant="ghost"
                              size="sm"
                              isDisabled={isLocked}
                              onClick={() => removeAcceptanceItem(index)}
                            />
                          </HStack>
                        </ListRow>
                      )
                    }

                    if (item.kind === 'raw') {
                      return (
                        <ListRow key={item.key} gap={1}>
                          <HStack
                            hAlign="between"
                            vAlign="start"
                            wrap="wrap"
                            gap={2}
                          >
                            <VStack gap={1}>
                              <HStack gap={2} vAlign="center" wrap="wrap">
                                <Text type="supporting">旧格式</Text>
                                <Text type="supporting" weight="semibold">
                                  验收标准 {index + 1}
                                </Text>
                              </HStack>
                              <Text type="body" maxLines={2}>
                                {describeRawAcceptance(item.value)}
                              </Text>
                              <Text type="supporting">
                                旧格式条目，保存时原样保留。
                              </Text>
                            </VStack>
                            <Button
                              label="删除"
                              icon={<Icon icon={XMarkIcon} size="sm" />}
                              variant="ghost"
                              size="sm"
                              isDisabled={isLocked}
                              onClick={() => removeAcceptanceItem(index)}
                            />
                          </HStack>
                        </ListRow>
                      )
                    }

                    const extraKeys = acceptanceExtraKeys(item)
                    return (
                      <ListRow key={item.key} gap={2}>
                        <VStack gap={2}>
                          <HStack
                            hAlign="between"
                            vAlign="center"
                            wrap="wrap"
                            gap={2}
                          >
                            <HStack gap={2} vAlign="center" wrap="wrap">
                              <Text type="supporting">结构化</Text>
                              <Text type="supporting" weight="semibold">
                                验收标准 {index + 1}
                              </Text>
                              {extraKeys.length > 0 && (
                                <Text type="supporting">
                                  保留额外字段：{extraKeys.join('、')}
                                </Text>
                              )}
                            </HStack>
                            <Button
                              label="删除"
                              icon={<Icon icon={XMarkIcon} size="sm" />}
                              variant="ghost"
                              size="sm"
                              isDisabled={isLocked}
                              onClick={() => removeAcceptanceItem(index)}
                            />
                          </HStack>

                          <TextInput
                            label="场景"
                            value={item.scenario}
                            onChange={(val) =>
                              updateAcceptanceField(index, 'scenario', val)
                            }
                            placeholder="例如：未发货订单申请退款"
                            size="sm"
                            isDisabled={isLocked}
                          />

                          <HStack gap={2} wrap="wrap">
                            <StackItem size="fill">
                              <TextInput
                                label="前提"
                                value={item.given}
                                onChange={(val) =>
                                  updateAcceptanceField(index, 'given', val)
                                }
                                placeholder="例如：订单已支付且未发货"
                                size="sm"
                                isDisabled={isLocked}
                              />
                            </StackItem>
                            <StackItem size="fill">
                              <TextInput
                                label="动作"
                                value={item.when}
                                onChange={(val) =>
                                  updateAcceptanceField(index, 'when', val)
                                }
                                placeholder="例如：客服提交退款申请"
                                size="sm"
                                isDisabled={isLocked}
                              />
                            </StackItem>
                          </HStack>

                          <TextInput
                            label="预期"
                            value={item.then}
                            onChange={(val) =>
                              updateAcceptanceField(index, 'then', val)
                            }
                            placeholder="例如：财务复核后原路退回并生成退款流水"
                            size="sm"
                            isDisabled={isLocked}
                          />
                        </VStack>
                      </ListRow>
                    )
                  })}
                </ListRows>
              )}
            </VStack>

            <RequirementEstimateSection
              isLocked={isLocked}
              canEditEstimate={canEditEstimate}
              totalHours={totalHours}
              hoursDraft={hoursDraft}
              setHoursDraft={setHoursDraft}
              sharedBackendEnabled={sharedBackendEnabled}
              onToggleSharedBackend={handleToggleSharedBackend}
              backendBaseBeforeFactor={backendBaseBeforeFactor}
              estimatePending={estimatePending}
              closurePassed={closurePassed}
              estimateMutation={estimateMutation}
            />
          </VStack>
        </LayoutContent>
      }
      footer={
        <LayoutFooter padding={3}>
          <HStack hAlign="end" gap={2} wrap="wrap">
            <Button label="取消" variant="secondary" onClick={onClose} />
            <Button
              label="保存修改"
              variant="primary"
              isLoading={saveMutation.isPending}
              isDisabled={isLocked || !name.trim()}
              onClick={() => saveMutation.mutate()}
            />
          </HStack>
        </LayoutFooter>
      }
    />
  )
}

export function RequirementDetailDrawer({
  projectId,
  requirement,
  isLocked,
  onClose,
  onSaved,
}: {
  projectId: string
  requirement: ProjectRequirement | null
  isLocked: boolean
  onClose: () => void
  onSaved: (updatedName: string) => void | Promise<void>
}) {
  return (
    <Drawer
      isOpen={Boolean(requirement)}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      label="需求详情与编辑"
      width={680}
    >
      {requirement && (
        <RequirementDetailForm
          key={requirement.id}
          projectId={projectId}
          requirement={requirement}
          isLocked={isLocked}
          onClose={onClose}
          onSaved={onSaved}
        />
      )}
    </Drawer>
  )
}
