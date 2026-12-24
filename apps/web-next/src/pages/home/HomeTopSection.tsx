import { Heading, VStack } from '@astryxdesign/core'
import { HomeProjectIntake } from './HomeProjectIntake'

export function HomeTopSection({
  displayName,
  allowCreate,
}: {
  displayName: string
  allowCreate: boolean
}) {
  return (
    <VStack gap={3}>
      <Heading level={2}>你好，{displayName}</Heading>
      {allowCreate && <HomeProjectIntake />}
    </VStack>
  )
}
