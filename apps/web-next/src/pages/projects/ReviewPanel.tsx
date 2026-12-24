import { Heading, HStack, StackItem, Text, VStack } from '@astryxdesign/core'
import { List, ListItem } from '@astryxdesign/core/List'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import {
  listProjectMemory,
  type ProjectDetail,
  type UserInfo,
} from '../../api/client'
import { useConfirmationState } from '../../api/confirmation'
import { canReviewPromotions } from '../../auth/permissions'
import type { WorkspaceTab } from '../../shell/router'
import { ConfirmationPanel } from './ConfirmationPanel'
import { ProjectMembersPanel } from './ProjectMembersPanel'
import { ProjectMemoryPanel } from './ProjectMemoryPanel'
import { PromotionQuickApprove } from './PromotionQuickApprove'
import { LockHoursPanel } from './review-panel/LockHoursPanel'
import { REVIEW_SECTIONS, type ReviewSection } from './review-panel/types'
import type { DraftAdjustment } from './reviewAdjustments'

const settingsStyles = stylex.create({
  layout: {
    display: 'flex',
    flex: 1,
    height: '100%',
    minHeight: 0,
    overflow: 'hidden',
    '@media (max-width: 1020px)': {
      flexDirection: 'column',
      height: 'auto',
      overflow: 'auto',
    },
  },
  nav: {
    width: 204,
    flexShrink: 0,
    backgroundColor: colorVars['--color-background-muted'],
    borderRightWidth: 1,
    borderRightStyle: 'solid',
    borderRightColor: colorVars['--color-border'],
    '@media (max-width: 1020px)': {
      width: '100%',
      borderRightWidth: 0,
      borderBottomWidth: 1,
      borderBottomStyle: 'solid',
      borderBottomColor: colorVars['--color-border'],
    },
  },
  navItemSelected: {
    backgroundColor: colorVars['--color-background-card'],
    borderRadius: radiusVars['--radius-element'],
    fontWeight: 600,
  },
  count: {
    color: colorVars['--color-warning'],
  },
  content: {
    minWidth: 0,
    minHeight: 0,
    height: '100%',
    '@media (max-width: 1020px)': {
      height: 'auto',
    },
  },
})

/**
 * 「定稿与管理」一级画布：左侧子菜单收口锁版核定、客户确认、项目记忆与成员，
 * 右侧详情区复用真实面板，不另造原型里的演示卡。
 */
export function ReviewPanel({
  project,
  user,
  promotedCount: _promotedCount = 0,
  onPromoted = () => undefined,
  draftAdjustments,
  setDraftAdjustments,
  comment,
  setComment,
  onNavigateTab,
}: {
  project: ProjectDetail
  user: UserInfo
  /** 最近一次批准抽取的可复用资产数；>0 时展示「当场一键入库」。 */
  promotedCount?: number
  onPromoted?: (count: number) => void
  /** 调时草稿与意见由工作台持有：顶栏与面板批准共用同一份数据。 */
  draftAdjustments: Record<string, DraftAdjustment>
  setDraftAdjustments: (
    value:
      | Record<string, DraftAdjustment>
      | ((
          prev: Record<string, DraftAdjustment>,
        ) => Record<string, DraftAdjustment>),
  ) => void
  comment: string
  setComment: (value: string) => void
  onNavigateTab?: (tab: WorkspaceTab) => void
}) {
  const allowPromotions = canReviewPromotions(user)
  const allowPromotionApprove = user.permissions.includes('promotion.approve')
  const [section, setSection] = useState<ReviewSection>('lock')
  const confirmation = useConfirmationState(project.id)
  const openConfirmCount =
    confirmation.data?.questions.filter(
      (question) => question.required && !question.answer,
    ).length ?? 0
  const memoryQuery = useQuery({
    queryKey: ['project-memory', project.id],
    queryFn: () => listProjectMemory(project.id, { status: 'active' }),
  })
  const activeMemoryCount = memoryQuery.data?.stats.total_active ?? 0
  const sectionCount: Record<ReviewSection, number> = {
    lock: 0,
    confirm: openConfirmCount,
    memory: activeMemoryCount,
    meta: 0,
  }

  return (
    <HStack gap={0} xstyle={settingsStyles.layout}>
      <StackItem size="static" xstyle={settingsStyles.nav}>
        <VStack gap={1} padding={2}>
          <List density="compact">
            {REVIEW_SECTIONS.map((item) => {
              const count = sectionCount[item.key]
              return (
                <ListItem
                  key={item.key}
                  label={item.label}
                  isSelected={section === item.key}
                  xstyle={[
                    section === item.key && settingsStyles.navItemSelected,
                  ]}
                  endContent={
                    count > 0 ? (
                      <Text
                        type="supporting"
                        hasTabularNumbers
                        xstyle={settingsStyles.count}
                      >
                        {count}
                      </Text>
                    ) : undefined
                  }
                  onClick={() => setSection(item.key)}
                />
              )
            })}
          </List>
        </VStack>
      </StackItem>
      <StackItem size="fill" xstyle={settingsStyles.content}>
        <VStack
          gap={3}
          padding={4}
          isScrollable
          height="100%"
          style={{ minHeight: 0 }}
        >
          {section === 'lock' && (
            <>
              <VStack gap={1}>
                <Heading level={3}>锁版送审与工时核定</Heading>
                <Text type="supporting">
                  逐项复核五岗位工时与门禁，批准后自动解锁合同附件。
                </Text>
              </VStack>
              {allowPromotions && (
                <PromotionQuickApprove
                  projectId={project.id}
                  canQuickApprove={allowPromotionApprove}
                />
              )}
              <LockHoursPanel
                project={project}
                user={user}
                draftAdjustments={draftAdjustments}
                setDraftAdjustments={setDraftAdjustments}
                comment={comment}
                setComment={setComment}
                onPromoted={onPromoted}
                onNavigateTab={onNavigateTab}
              />
            </>
          )}
          {section === 'confirm' && (
            <>
              <VStack gap={1}>
                <Heading level={3}>客户确认记录</Heading>
                <Text type="supporting">
                  必答问题的确认证据链：回答、按常规收起与微信话术复制。
                </Text>
              </VStack>
              <ConfirmationPanel project={project} />
            </>
          )}
          {section === 'memory' && (
            <>
              <VStack gap={1}>
                <Heading level={3}>项目记忆</Heading>
                <Text type="supporting">
                  沉淀沟通中的事实、决策与客户偏好，随时可查。
                </Text>
              </VStack>
              <ProjectMemoryPanel projectId={project.id} />
            </>
          )}
          {section === 'meta' && (
            <>
              <VStack gap={1}>
                <Heading level={3}>项目信息与成员</Heading>
                <Text type="supporting">项目元信息与参与成员管理。</Text>
              </VStack>
              <ProjectMembersPanel project={project} />
            </>
          )}
        </VStack>
      </StackItem>
    </HStack>
  )
}
