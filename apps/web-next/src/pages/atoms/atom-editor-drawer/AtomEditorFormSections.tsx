import {
  Button,
  Card,
  HStack,
  Icon,
  Selector,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { PlusIcon, TrashIcon } from '@heroicons/react/24/outline'
import { CRITERION_CATEGORY_OPTIONS } from './constants'
import type { AcceptanceDraft, CriterionCategory, RuleDraft } from './types'

type AcceptanceSectionProps = {
  acceptance: AcceptanceDraft[]
  addAcceptance: () => void
  updateAcceptance: (
    localId: string,
    patch: Partial<Omit<AcceptanceDraft, 'localId'>>,
  ) => void
  removeAcceptance: (localId: string) => void
}

export function AcceptanceSection({
  acceptance,
  addAcceptance,
  updateAcceptance,
  removeAcceptance,
}: AcceptanceSectionProps) {
  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center">
        <VStack gap={4}>
          <Text type="label" weight="semibold">
            验收标准清单
          </Text>
          <Text type="supporting">发布需至少 1 条主流程验收</Text>
        </VStack>
        <Button
          label="加一条"
          variant="secondary"
          size="sm"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={addAcceptance}
        />
      </HStack>

      {acceptance.length === 0 ? (
        <Text type="supporting">暂无，点「加一条」新增</Text>
      ) : (
        <VStack gap={3}>
          {acceptance.map((item, index) => (
            <Card key={item.localId} variant="muted" padding={3}>
              <VStack gap={2}>
                <HStack hAlign="between" vAlign="center" gap={2}>
                  <HStack gap={2} vAlign="center">
                    <Text type="supporting" hasTabularNumbers>
                      #{index + 1}
                    </Text>
                    <Selector
                      label="验收类别"
                      isLabelHidden
                      size="sm"
                      variant="secondary"
                      value={item.category}
                      onChange={(val) =>
                        updateAcceptance(item.localId, {
                          category: (val as CriterionCategory) || 'main',
                        })
                      }
                      options={CRITERION_CATEGORY_OPTIONS}
                      width={120}
                    />
                  </HStack>
                  <Button
                    label="删除"
                    variant="ghost"
                    size="sm"
                    icon={<Icon icon={TrashIcon} size="sm" />}
                    onClick={() => removeAcceptance(item.localId)}
                  />
                </HStack>

                <TextInput
                  label="验收场景"
                  value={item.scenario}
                  onChange={(val) =>
                    updateAcceptance(item.localId, { scenario: val })
                  }
                  placeholder="例如：正常提交多温层冷链订单并生成分温层履约单"
                />
                <HStack gap={2} wrap="wrap">
                  <StackItem size="fill">
                    <TextInput
                      label="前提（Given）"
                      value={item.given}
                      onChange={(val) =>
                        updateAcceptance(item.localId, { given: val })
                      }
                      placeholder="前置条件"
                    />
                  </StackItem>
                  <StackItem size="fill">
                    <TextInput
                      label="动作（When）"
                      value={item.when}
                      onChange={(val) =>
                        updateAcceptance(item.localId, { when: val })
                      }
                      placeholder="触发操作"
                    />
                  </StackItem>
                </HStack>
                <TextInput
                  label="预期结果（Then）"
                  value={item.then}
                  onChange={(val) =>
                    updateAcceptance(
                      item.localId,
                      // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
                      { then: val },
                    )
                  }
                  placeholder="可验证的系统输出或状态变化"
                />
              </VStack>
            </Card>
          ))}
        </VStack>
      )}
    </VStack>
  )
}

type RulesSectionProps = {
  rules: RuleDraft[]
  addRule: () => void
  updateRule: (localId: string, text: string) => void
  removeRule: (localId: string) => void
}

export function RulesSection({
  rules,
  addRule,
  updateRule,
  removeRule,
}: RulesSectionProps) {
  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center">
        <VStack gap={4}>
          <Text type="label" weight="semibold">
            核心业务规则
          </Text>
          <Text type="supporting">发布需至少 1 条规则</Text>
        </VStack>
        <Button
          label="加一条"
          variant="secondary"
          size="sm"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={addRule}
        />
      </HStack>

      {rules.length === 0 ? (
        <Text type="supporting">暂无业务规则。</Text>
      ) : (
        <VStack gap={2}>
          {rules.map((rule, index) => (
            <HStack key={rule.localId} gap={2} vAlign="center">
              <Text type="supporting">{index + 1}.</Text>
              <StackItem size="fill">
                <TextInput
                  label={`业务规则 ${index + 1}`}
                  isLabelHidden
                  value={rule.text}
                  onChange={(val) => updateRule(rule.localId, val)}
                  placeholder="例如：同一订单包含冷冻与常温商品时自动拆分为独立履约子单"
                />
              </StackItem>
              <Button
                label="删除"
                variant="ghost"
                size="sm"
                icon={<Icon icon={TrashIcon} size="sm" />}
                onClick={() => removeRule(rule.localId)}
              />
            </HStack>
          ))}
        </VStack>
      )}
    </VStack>
  )
}
