import {
  Button,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import type { Dispatch, SetStateAction } from 'react'
import type { ParamDraftRow } from './ruleFlowsShared'

export function RuleParamsEditor({
  ruleParams,
  setRuleParams,
}: {
  ruleParams: ParamDraftRow[]
  setRuleParams: Dispatch<SetStateAction<ParamDraftRow[]>>
}) {
  return (
    <VStack gap={2}>
      <HStack hAlign="between" vAlign="center">
        <Text type="supporting" weight="semibold">
          可调参数表
        </Text>
        <Button
          label="+ 添加参数"
          size="sm"
          variant="secondary"
          onClick={() =>
            setRuleParams((prev) => [
              ...prev,
              {
                id: `p-${Date.now()}`,
                key: '',
                value: '',
                unit: '',
              },
            ])
          }
        />
      </HStack>
      {ruleParams.map((row) => (
        <HStack key={row.id} gap={2} vAlign="end" wrap="wrap">
          <StackItem size="fill" style={{ minWidth: '8rem' }}>
            <TextInput
              label="参数键"
              value={row.key}
              onChange={(val) =>
                setRuleParams((prev) =>
                  prev.map((item) =>
                    item.id === row.id ? { ...item, key: val } : item,
                  ),
                )
              }
              placeholder="timeout_minutes"
              size="sm"
            />
          </StackItem>
          <StackItem size="static" style={{ width: '7rem' }}>
            <TextInput
              label="默认值"
              value={row.value}
              onChange={(val) =>
                setRuleParams((prev) =>
                  prev.map((item) =>
                    item.id === row.id ? { ...item, value: val } : item,
                  ),
                )
              }
              placeholder="30"
              size="sm"
            />
          </StackItem>
          <StackItem size="fill" style={{ minWidth: '8rem' }}>
            <TextInput
              label="单位 / 范围说明"
              value={row.unit}
              onChange={(val) =>
                setRuleParams((prev) =>
                  prev.map((item) =>
                    item.id === row.id ? { ...item, unit: val } : item,
                  ),
                )
              }
              placeholder="分钟（10-120）"
              size="sm"
            />
          </StackItem>
          <Button
            label="删除"
            size="sm"
            variant="ghost"
            onClick={() =>
              setRuleParams((prev) => prev.filter((item) => item.id !== row.id))
            }
          />
        </HStack>
      ))}
    </VStack>
  )
}
