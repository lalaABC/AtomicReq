import {
  ClickableCard,
  Heading,
  HStack,
  Icon,
  Text,
  VStack,
} from '@astryxdesign/core'
import { ChatBubbleLeftRightIcon } from '@heroicons/react/24/outline'
import { PROMPT_STARTERS } from './constants'

export function ChatWelcome({
  sending,
  locked,
  onFillComposer,
}: {
  sending: boolean
  locked: boolean
  onFillComposer: (text: string) => void
}) {
  return (
    <VStack gap={4} hAlign="center" padding={4}>
      <VStack gap={2} hAlign="center">
        <Icon icon={ChatBubbleLeftRightIcon} size="lg" color="secondary" />
        <Heading level={3}>把客户原话交给需求装配助手</Heading>
        <Text type="supporting">粘贴客户原话，AI 自动匹配标准资产。</Text>
      </VStack>
      <VStack gap={2} width="100%">
        {PROMPT_STARTERS.map((starter) => (
          <ClickableCard
            key={starter.title}
            label={`填入示例：${starter.title}`}
            padding={3}
            variant="muted"
            isDisabled={sending || locked}
            onClick={() => onFillComposer(starter.prompt)}
          >
            <HStack hAlign="between" vAlign="center" gap={2} wrap="nowrap">
              <VStack gap={1}>
                <Text type="body" weight="semibold">
                  {starter.title}
                </Text>
                <Text type="supporting">{starter.desc}</Text>
              </VStack>
              <Text type="supporting">点击填入</Text>
            </HStack>
          </ClickableCard>
        ))}
      </VStack>
    </VStack>
  )
}
