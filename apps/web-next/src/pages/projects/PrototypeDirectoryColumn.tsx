import {
  Button,
  HStack,
  Icon,
  IconButton,
  StackItem,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { LockClosedIcon, LockOpenIcon } from '@heroicons/react/24/outline'
import { type PageGenStatus, pageGenStatusMeta } from './projectPrototypeModel'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeAnnotationsState } from './usePrototypeAnnotations'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  annotations: PrototypeAnnotationsState
}

export function PrototypeDirectoryColumn({
  core,
  directory,
  generation,
  stage,
  actions,
  annotations,
}: Props) {
  const { lockedPages, project, busy, lockingPageId, activePrototype } = core
  const {
    directoryItems,
    groupedDirectory,
    pendingMissingPages,
    selectedPageId,
    backendOnlyRequirements,
  } = directory
  const { pageGenStatus } = generation
  const { selectPage } = stage
  const { toggleLockMutation } = annotations
  const { triggerGenerateSinglePage } = actions

  return (
    <VStack gap={3} padding={2} xstyle={protoStyles.leftCol}>
      <HStack hAlign="between" vAlign="center" gap={2} paddingInline={1}>
        <Text type="body" weight="semibold">
          页面目录
        </Text>
        <HStack gap={1} vAlign="center">
          {lockedPages.length > 0 && (
            <Text type="supporting" hasTabularNumbers>
              精修锁 {lockedPages.length}
            </Text>
          )}
          <Text type="supporting" hasTabularNumbers>
            {directoryItems.length}
          </Text>
        </HStack>
      </HStack>

      <VStack gap={2}>
        {groupedDirectory.map((group) => (
          <VStack key={group.channel} gap={1}>
            <HStack paddingInline={1} paddingBlock={0.5}>
              <Text type="supporting" weight="semibold">
                {group.title}
              </Text>
            </HStack>
            {group.items.map((item) => {
              const isActive = item.id === selectedPageId
              const hasGenStatus = Object.keys(pageGenStatus).length > 0
              const genStatus = hasGenStatus
                ? (pageGenStatus[item.id] as PageGenStatus | undefined)
                : undefined
              const statusMeta = genStatus ? pageGenStatusMeta(genStatus) : null
              return (
                <HStack
                  key={item.id}
                  gap={1}
                  vAlign="center"
                  hAlign="between"
                  paddingInline={2}
                  paddingBlock={1}
                  xstyle={[
                    protoStyles.navRow,
                    isActive && protoStyles.navRowActive,
                  ]}
                  onClick={() => selectPage(item)}
                >
                  <VStack
                    gap={0}
                    role="button"
                    tabIndex={0}
                    aria-label={`${item.title} · ${item.module}`}
                    xstyle={protoStyles.navRowClickArea}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault()
                        selectPage(item)
                      }
                    }}
                  >
                    <HStack gap={1} vAlign="center" wrap="nowrap">
                      {statusMeta && (
                        <StatusDot
                          variant={statusMeta.variant}
                          isPulsing={genStatus === 'generating'}
                          label={statusMeta.label}
                        />
                      )}
                      <Text
                        type="body"
                        weight={isActive ? 'semibold' : 'normal'}
                        color={isActive ? 'accent' : 'primary'}
                        maxLines={1}
                      >
                        {item.title}
                      </Text>
                    </HStack>
                  </VStack>
                  <StackItem size="static">
                    <IconButton
                      label={item.locked ? '解锁精修保护' : '开启精修锁'}
                      tooltip={
                        item.locked
                          ? '已加人工精修锁，点击解锁'
                          : '开启人工精修锁，防覆盖重绘'
                      }
                      size="sm"
                      variant="ghost"
                      icon={
                        <Icon
                          icon={item.locked ? LockClosedIcon : LockOpenIcon}
                          size="sm"
                          color={item.locked ? 'warning' : 'secondary'}
                        />
                      }
                      isLoading={lockingPageId === item.id}
                      isDisabled={
                        busy ||
                        project.revision_locked ||
                        !activePrototype ||
                        toggleLockMutation.isPending
                      }
                      onClick={(event) => {
                        event.stopPropagation()
                        toggleLockMutation.mutate({
                          targetPageId: item.id,
                          locked: item.locked,
                        })
                      }}
                    />
                  </StackItem>
                </HStack>
              )
            })}
          </VStack>
        ))}
      </VStack>

      {pendingMissingPages.length > 0 && (
        <VStack gap={2} padding={2} xstyle={protoStyles.summaryBox}>
          <Text type="supporting" weight="semibold">
            待补画页面 ({pendingMissingPages.length})
          </Text>
          <VStack gap={1}>
            {pendingMissingPages.map((page) => (
              <HStack key={page.id} hAlign="between" vAlign="center" gap={1}>
                <Text type="supporting" maxLines={1}>
                  {page.name}
                </Text>
                <StackItem size="static">
                  <Button
                    label="补画"
                    size="sm"
                    variant="secondary"
                    isDisabled={busy || project.revision_locked}
                    onClick={() => triggerGenerateSinglePage(page)}
                  />
                </StackItem>
              </HStack>
            ))}
          </VStack>
        </VStack>
      )}

      {backendOnlyRequirements.length > 0 && (
        <VStack gap={1} padding={2} xstyle={protoStyles.summaryBox}>
          <Text type="supporting" weight="semibold">
            纯后台跳过 ({backendOnlyRequirements.length})
          </Text>
          <Text type="supporting" maxLines={3}>
            {backendOnlyRequirements.map((req) => req.name).join('、')}
          </Text>
        </VStack>
      )}
    </VStack>
  )
}
