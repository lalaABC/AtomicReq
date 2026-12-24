import {
  Button,
  Divider,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import { AcceptanceSection, RulesSection } from './AtomEditorFormSections'
import {
  REUSE_SCOPE_OPTIONS,
  ROLE_FIELDS,
  ROLE_OPTIONS,
  TECH_STACK_GROUPS,
  TERMINAL_OPTIONS,
} from './constants'
import { formatDays, formatHours } from './helpers'
import type { FormProps, ReuseScope } from './types'
import { useAtomEditorForm } from './useAtomEditorForm'

export function AtomEditorForm(props: FormProps) {
  const { isEdit, onClose } = props
  const {
    acceptance,
    addAcceptance,
    addRule,
    code,
    currentStatusMeta,
    currentVersion,
    estimate,
    formError,
    isEditingDraft,
    modulePath,
    name,
    removeAcceptance,
    removeRule,
    reuseScope,
    roles,
    rules,
    saveMutation,
    semver,
    setCode,
    setEstimate,
    setName,
    setModulePath,
    setReuseScope,
    setRoles,
    setSemver,
    setStatement,
    setTechStacks,
    setTerminals,
    statement,
    submitIntent,
    techStacks,
    terminals,
    toggleItem,
    totalHours,
    updateAcceptance,
    updateRule,
  } = useAtomEditorForm(props)

  return (
    <VStack gap={4}>
      {isEdit && currentVersion && (
        <Banner
          status={isEditingDraft ? 'info' : 'warning'}
          title={
            isEditingDraft
              ? `当前正在编辑草稿版本 v${currentVersion.semver}`
              : `当前版本 v${currentVersion.semver}（${currentStatusMeta?.label ?? currentVersion.status}）不可原地改写`
          }
          description={
            isEditingDraft
              ? '保存草稿原地更新，发布后转为已发布'
              : `将基于 v${currentVersion.semver} 派生 v${semver}，历史版本不可篡改。`
          }
        />
      )}

      {formError && (
        <Banner status="error" title="保存未完成" description={formError} />
      )}

      {/* 基础信息 */}
      <VStack gap={3}>
        <Text type="label" weight="semibold">
          基础信息
        </Text>
        <HStack gap={3} wrap="wrap">
          <StackItem size="fill">
            <TextInput
              label="标准功能编码（自动生成，可微调）"
              value={code}
              onChange={setCode}
              placeholder="例如：AT-001"
              isRequired
              isDisabled={isEdit}
            />
          </StackItem>
          <StackItem size="fill">
            <TextInput
              label={isEdit && !isEditingDraft ? '新派生版本号' : '版本号'}
              value={semver}
              onChange={setSemver}
              placeholder="0.1.0"
              isRequired
              isDisabled={isEdit && isEditingDraft}
            />
          </StackItem>
        </HStack>

        <TextInput
          label="标准功能名称"
          value={name}
          onChange={setName}
          placeholder="例如：多温层冷链按箱报货车"
          isRequired
        />

        <HStack gap={3} wrap="wrap">
          <StackItem size="fill">
            <TextInput
              label="所属模块路径"
              value={modulePath}
              onChange={setModulePath}
              placeholder="例如：商品交易 / 购物车与下单"
            />
          </StackItem>
          <StackItem size="fill">
            <Selector
              label="复用范围"
              value={reuseScope}
              onChange={(value) =>
                setReuseScope((value as ReuseScope) || 'generic')
              }
              options={REUSE_SCOPE_OPTIONS}
            />
          </StackItem>
        </HStack>

        <TextArea
          label="功能说明"
          value={statement}
          onChange={setStatement}
          rows={3}
          placeholder="业务目标、交互范围与交付边界"
          isRequired
        />
      </VStack>

      <Divider />

      {/* 复选技术栈胶囊 */}
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center">
          <Text type="label" weight="semibold">
            支持技术栈
          </Text>
          <Text type="supporting" hasTabularNumbers>
            已选 {techStacks.length} 项
          </Text>
        </HStack>
        {TECH_STACK_GROUPS.map((section) => (
          <VStack key={section.group} gap={4}>
            <Text type="supporting">{section.group}</Text>
            <HStack gap={2} wrap="wrap">
              {section.options.map((option) => (
                <ToggleButton
                  key={option}
                  label={option}
                  size="sm"
                  isPressed={techStacks.includes(option)}
                  onPressedChange={() => toggleItem(setTechStacks, option)}
                />
              ))}
            </HStack>
          </VStack>
        ))}
      </VStack>

      <Divider />

      {/* 适用终端与适用角色 */}
      <VStack gap={3}>
        <Text type="label" weight="semibold">
          适用范围
        </Text>
        <VStack gap={4}>
          <Text type="supporting">适用终端</Text>
          <HStack gap={2} wrap="wrap">
            {TERMINAL_OPTIONS.map((item) => (
              <ToggleButton
                key={item}
                label={item}
                size="sm"
                isPressed={terminals.includes(item)}
                onPressedChange={() => toggleItem(setTerminals, item)}
              />
            ))}
          </HStack>
        </VStack>
        <VStack gap={4}>
          <Text type="supporting">适用角色</Text>
          <HStack gap={2} wrap="wrap">
            {ROLE_OPTIONS.map((item) => (
              <ToggleButton
                key={item}
                label={item}
                size="sm"
                isPressed={roles.includes(item)}
                onPressedChange={() => toggleItem(setRoles, item)}
              />
            ))}
          </HStack>
        </VStack>
      </VStack>

      <Divider />

      {/* 五岗位直接复用工时 */}
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="label" weight="semibold">
            五岗位直接复用工时（1 人天 = 8 小时）
          </Text>
          <Text type="supporting" hasTabularNumbers>
            合计 {formatHours(totalHours)} / {formatDays(totalHours)}
          </Text>
        </HStack>
        <HStack gap={2} wrap="wrap">
          {ROLE_FIELDS.map((field) => (
            <StackItem key={field.key} size="fill">
              <TextInput
                label={field.label}
                value={estimate[field.key]}
                onChange={(val) =>
                  setEstimate((prev) => ({
                    ...prev,
                    [field.key]: val,
                  }))
                }
                placeholder="0"
              />
            </StackItem>
          ))}
        </HStack>
      </VStack>

      <Divider />

      {/* 结构化验收标准有序列表 */}
      <AcceptanceSection
        acceptance={acceptance}
        addAcceptance={addAcceptance}
        updateAcceptance={updateAcceptance}
        removeAcceptance={removeAcceptance}
      />

      <Divider />

      {/* 核心业务规则（结构化列表） */}
      <RulesSection
        rules={rules}
        addRule={addRule}
        updateRule={updateRule}
        removeRule={removeRule}
      />

      <Divider />

      {/* 底部操作区 */}
      <HStack hAlign="end" gap={2}>
        <Button
          label="取消"
          variant="secondary"
          isDisabled={saveMutation.isPending}
          onClick={onClose}
        />
        <Button
          label="保存草稿"
          variant="secondary"
          isLoading={saveMutation.isPending && submitIntent === 'draft'}
          isDisabled={saveMutation.isPending}
          onClick={() => saveMutation.mutate(false)}
        />
        <Button
          label="保存并发布"
          variant="primary"
          isLoading={saveMutation.isPending && submitIntent === 'publish'}
          isDisabled={saveMutation.isPending}
          onClick={() => saveMutation.mutate(true)}
        />
      </HStack>
    </VStack>
  )
}
