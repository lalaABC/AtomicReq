import {
  Button,
  Card,
  HStack,
  Selector,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import type { Dispatch, SetStateAction } from 'react'
import {
  STEP_TYPE_OPTIONS,
  type StepDraftRow,
  type StepTypeValue,
} from './ruleFlowsShared'

export function FlowStepsEditor({
  flowSteps,
  setFlowSteps,
}: {
  flowSteps: StepDraftRow[]
  setFlowSteps: Dispatch<SetStateAction<StepDraftRow[]>>
}) {
  return (
    <VStack gap={2}>
      <HStack hAlign="between" vAlign="center">
        <Text type="supporting" weight="semibold">
          多角色流转步骤链
        </Text>
        <Button
          label="+ 添加步骤"
          size="sm"
          variant="secondary"
          onClick={() =>
            setFlowSteps((prev) => [
              ...prev,
              {
                id: `s-${Date.now()}`,
                stepKey: `step_${prev.length + 1}`,
                stepType: 'approval',
                role: '',
                condition: '',
                rejectBranch: '',
              },
            ])
          }
        />
      </HStack>
      {flowSteps.map((row, index) => (
        <Card key={row.id} variant="muted" padding={3}>
          <VStack gap={2}>
            <HStack hAlign="between" vAlign="center">
              <Text type="supporting" weight="semibold">
                第 {index + 1} 步
              </Text>
              <Button
                label="删除"
                size="sm"
                variant="ghost"
                isDisabled={flowSteps.length <= 1}
                onClick={() =>
                  setFlowSteps((prev) =>
                    prev.filter((item) => item.id !== row.id),
                  )
                }
              />
            </HStack>
            <HStack gap={2} wrap="wrap">
              <StackItem size="static" style={{ width: '9rem' }}>
                <TextInput
                  label="步骤标识"
                  value={row.stepKey}
                  onChange={(val) =>
                    setFlowSteps((prev) =>
                      prev.map((item) =>
                        item.id === row.id ? { ...item, stepKey: val } : item,
                      ),
                    )
                  }
                  size="sm"
                />
              </StackItem>
              <Selector
                label="节点类型"
                value={row.stepType}
                onChange={(val) =>
                  val &&
                  setFlowSteps((prev) =>
                    prev.map((item) =>
                      item.id === row.id
                        ? {
                            ...item,
                            stepType: val as StepTypeValue,
                          }
                        : item,
                    ),
                  )
                }
                options={STEP_TYPE_OPTIONS}
                size="sm"
                width={150}
              />
              <StackItem size="fill" style={{ minWidth: '8rem' }}>
                <TextInput
                  label="执行角色"
                  value={row.role}
                  onChange={(val) =>
                    setFlowSteps((prev) =>
                      prev.map((item) =>
                        item.id === row.id ? { ...item, role: val } : item,
                      ),
                    )
                  }
                  placeholder="如：商务组长"
                  size="sm"
                />
              </StackItem>
            </HStack>
            <HStack gap={2} wrap="wrap">
              <StackItem size="fill" style={{ minWidth: '12rem' }}>
                <TextInput
                  label="通过条件 / 动作说明"
                  value={row.condition}
                  onChange={(val) =>
                    setFlowSteps((prev) =>
                      prev.map((item) =>
                        item.id === row.id ? { ...item, condition: val } : item,
                      ),
                    )
                  }
                  size="sm"
                />
              </StackItem>
              <StackItem size="fill" style={{ minWidth: '12rem' }}>
                <TextInput
                  label="驳回分支说明（可选）"
                  value={row.rejectBranch}
                  onChange={(val) =>
                    setFlowSteps((prev) =>
                      prev.map((item) =>
                        item.id === row.id
                          ? { ...item, rejectBranch: val }
                          : item,
                      ),
                    )
                  }
                  size="sm"
                />
              </StackItem>
            </HStack>
          </VStack>
        </Card>
      ))}
    </VStack>
  )
}
