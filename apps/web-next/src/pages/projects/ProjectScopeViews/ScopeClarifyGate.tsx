import {
  Badge,
  Button,
  Card,
  Heading,
  HStack,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import type { ConfirmationQuestionState } from '../../../api/client'

export function ScopeClarifyGate({
  pendingConfirmCount,
  confirmationData,
  onBypassClarifyGate,
}: {
  pendingConfirmCount: number
  confirmationData: ConfirmationQuestionState[]
  onBypassClarifyGate: () => void
}) {
  return (
    <VStack gap={4} padding={4} isScrollable style={{ flex: 1, minHeight: 0 }}>
      <Card padding={4}>
        <VStack gap={3}>
          <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
            <Heading level={3}>
              正在澄清关键业务口径（剩余 {pendingConfirmCount} 题）
            </Heading>
            <Badge
              variant="warning"
              label={`待确认 ${pendingConfirmCount} 题`}
            />
          </HStack>
          <Text type="body">
            请在左侧 AI
            提问卡中逐项选择或输入，全部确认后系统将生成功能清单初稿，方便您继续完善逻辑并发起审查。
          </Text>
          <VStack gap={2}>
            {confirmationData.map((item) => {
              const answered = Boolean(item.answer?.trim())
              const skipped = !item.required && !answered
              return (
                <Card
                  key={`${item.run_id}/${item.index}`}
                  padding={3}
                  variant={answered || skipped ? 'transparent' : 'muted'}
                >
                  <VStack gap={1}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      <HStack
                        gap={2}
                        vAlign="center"
                        wrap="wrap"
                        style={{ flex: 1, minWidth: 0 }}
                      >
                        <StatusDot
                          variant={
                            answered
                              ? 'success'
                              : skipped
                                ? 'neutral'
                                : 'warning'
                          }
                          label={
                            answered ? '已确认' : skipped ? '已跳过' : '待确认'
                          }
                        />
                        <Text
                          type="body"
                          weight={answered || skipped ? undefined : 'semibold'}
                          wordBreak="break-word"
                        >
                          {item.question}
                        </Text>
                      </HStack>
                      <Text type="supporting" style={{ flexShrink: 0 }}>
                        {answered ? '已确认' : skipped ? '已跳过' : '待回答'}
                      </Text>
                    </HStack>
                    {answered && (
                      <Text type="supporting" wordBreak="break-word">
                        已确认口径：{item.answer}
                      </Text>
                    )}
                    {!answered && !skipped && item.why?.trim() && (
                      <Text type="supporting" wordBreak="break-word">
                        确认原因：{item.why.trim()}
                      </Text>
                    )}
                  </VStack>
                </Card>
              )
            })}
          </VStack>
          <HStack hAlign="end" gap={2} wrap="wrap">
            <Button
              label="跳过澄清，先看初稿"
              size="sm"
              variant="secondary"
              onClick={onBypassClarifyGate}
            />
          </HStack>
        </VStack>
      </Card>
    </VStack>
  )
}
