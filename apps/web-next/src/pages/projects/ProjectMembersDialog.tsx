import {
  Button,
  Card,
  HStack,
  Selector,
  Spinner,
  StackItem,
  Table,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import type { useProjectMembersDialog } from './useProjectMembersDialog'

type Props = {
  state: ReturnType<typeof useProjectMembersDialog>
  onClose: () => void
}

export function ProjectMembersDialog({ state, onClose }: Props) {
  const {
    memberProject,
    memberError,
    setMemberError,
    setSelectedCandidateId,
    membersQuery,
    memberCandidates,
    effectiveCandidateId,
    addMemberMutation,
    memberColumns,
  } = state

  return (
    <Dialog
      isOpen={Boolean(memberProject)}
      onOpenChange={(open) => {
        if (!open) {
          onClose()
        }
      }}
      purpose="info"
      width="min(42rem, 94vw)"
      maxHeight="min(88dvh, 46rem)"
      padding={4}
    >
      <VStack gap={0}>
        <DialogHeader
          title={`项目成员管理 · ${memberProject?.name ?? ''}`}
          subtitle="成员可直接访问本项目工作空间。"
          onOpenChange={(open) => {
            if (!open) {
              onClose()
            }
          }}
        />
        <VStack
          gap={3}
          padding={4}
          isScrollable
          style={{ maxHeight: 'min(64dvh, 34rem)' }}
        >
          {memberError && (
            <Banner
              status="error"
              title="成员操作失败"
              description={memberError}
              onDismiss={() => setMemberError(null)}
            />
          )}
          {membersQuery.isError && (
            <Banner
              status="error"
              title="读取成员列表失败"
              description={
                membersQuery.error instanceof Error
                  ? membersQuery.error.message
                  : '请稍后重试'
              }
            />
          )}
          <Card variant="muted" padding={3}>
            <VStack gap={2}>
              <Text type="label" weight="semibold">
                添加项目成员
              </Text>
              {membersQuery.isPending ? (
                <HStack hAlign="center" padding={2}>
                  <Spinner label="正在加载可添加同事…" />
                </HStack>
              ) : memberCandidates.length === 0 ? (
                <Text type="supporting">暂无可添加的同事。</Text>
              ) : (
                <HStack gap={2} vAlign="end" wrap="wrap">
                  <StackItem size="fill">
                    <Selector
                      label="选择同事"
                      isLabelHidden
                      width="100%"
                      value={effectiveCandidateId}
                      onChange={setSelectedCandidateId}
                      options={memberCandidates.map((user) => ({
                        value: user.id,
                        label: `${user.display_name}（${user.email}${user.department ? ` · ${user.department}` : ''}）`,
                      }))}
                    />
                  </StackItem>
                  <Button
                    label="添加成员"
                    variant="primary"
                    size="sm"
                    isLoading={addMemberMutation.isPending}
                    isDisabled={
                      !effectiveCandidateId || addMemberMutation.isPending
                    }
                    onClick={() =>
                      addMemberMutation.mutate(effectiveCandidateId)
                    }
                  />
                </HStack>
              )}
            </VStack>
          </Card>

          <VStack gap={2}>
            <HStack hAlign="between" vAlign="center">
              <Text type="label" weight="semibold">
                已加入成员
              </Text>
              <Text type="supporting" hasTabularNumbers>
                {membersQuery.data?.items.length ?? 0} 人
              </Text>
            </HStack>
            {membersQuery.isPending ? (
              <HStack hAlign="center" padding={4}>
                <Spinner label="正在读取项目成员…" />
              </HStack>
            ) : (membersQuery.data?.items.length ?? 0) === 0 ? (
              <EmptyState
                title="暂未添加协作参与成员"
                description="从上方选择同事加入协作。"
              />
            ) : (
              <Table
                data={membersQuery.data?.items ?? []}
                columns={memberColumns}
                idKey="id"
                density="compact"
                hasHover
              />
            )}
          </VStack>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="关闭"
            variant="secondary"
            onClick={() => {
              onClose()
            }}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
