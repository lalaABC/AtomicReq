import {
  Button,
  Card,
  HStack,
  Icon,
  IconButton,
  StackItem,
  StatusDot,
  Tab,
  TabList,
  Text,
  TextArea,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Selector } from '@astryxdesign/core/Selector'
import { TrashIcon } from '@heroicons/react/24/outline'
import { PrototypeDrawerGenerateTab } from './PrototypeDrawerGenerateTab'
import type { ProtoAgentSummaryItem } from './projectPrototypeModel'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeAnnotationsState } from './usePrototypeAnnotations'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeRunEventsState } from './usePrototypeRunEvents'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  demoMode: boolean
  canConfigureAi: boolean
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  annotations: PrototypeAnnotationsState
  events: PrototypeRunEventsState
  protoAgentSummary: ProtoAgentSummaryItem[]
}

export function PrototypeDrawer({
  demoMode,
  canConfigureAi,
  core,
  directory,
  generation,
  stage,
  actions,
  annotations,
  events,
  protoAgentSummary,
}: Props) {
  const { project, busy, drawerTab, setDrawerTab, setPendingRevise } = core
  const { directoryItems, selectedPageId, selectedPageItem } = directory
  const { annotateMode, setAnnotateMode } = stage
  const {
    pageAnnotations,
    reviseInstruction,
    setReviseInstruction,
    reviseSelector,
    setReviseSelector,
    reviseAnnotationId,
    setReviseAnnotationId,
    setRowId,
    fieldName,
    setFieldName,
    fieldNote,
    setFieldNote,
    required,
    setRequired,
    includedRows,
    selectedRow,
    resolveAnnotationMutation,
    deleteAnnotationMutation,
  } = annotations
  return (
    <Drawer
      isOpen={drawerTab !== null}
      onOpenChange={(open) => {
        if (!open) setDrawerTab(null)
      }}
      label="原型协作与操作面板"
      width={420}
    >
      <VStack gap={0} style={{ height: '100%' }}>
        <DrawerHeader
          title="原型协作与操作"
          onOpenChange={(open) => {
            if (!open) setDrawerTab(null)
          }}
        />
        <TabList
          value={drawerTab ?? 'annotations'}
          onChange={(val) =>
            setDrawerTab(val as 'annotations' | 'revise' | 'generate')
          }
          size="sm"
          layout="fill"
          hasDivider
          role="tablist"
          aria-label="原型右侧抽屉切换"
        >
          <Tab
            value="annotations"
            label={`批注 (${pageAnnotations.length})`}
            panelId="proto-drawer-annotations"
          />
          <Tab value="revise" label="局部修改" panelId="proto-drawer-revise" />
          <Tab
            value="generate"
            label="生成范围"
            panelId="proto-drawer-generate"
          />
        </TabList>

        <VStack gap={3} padding={3} xstyle={protoStyles.drawerBody}>
          {drawerTab === 'annotations' && (
            <VStack gap={3} id="proto-drawer-annotations" role="tabpanel">
              <HStack hAlign="between" vAlign="center" gap={2}>
                <Text type="supporting">
                  {annotateMode
                    ? '已开启：点击画布元素记录意见。'
                    : '开启后点击画布元素记录意见。'}
                </Text>
                <StackItem size="static">
                  <Button
                    label={annotateMode ? '关闭打点' : '开启打点'}
                    size="sm"
                    variant={annotateMode ? 'primary' : 'secondary'}
                    isDisabled={project.revision_locked}
                    onClick={() => setAnnotateMode((on) => !on)}
                  />
                </StackItem>
              </HStack>

              {pageAnnotations.length === 0 ? (
                <Card padding={3}>
                  <Text type="supporting">
                    暂无批注，开启打点后点击元素添加。
                  </Text>
                </Card>
              ) : (
                <VStack gap={2}>
                  {pageAnnotations.map((item, idx) => {
                    const isResolved = item.status === 'resolved'
                    return (
                      <Card key={item.id} padding={3}>
                        <VStack gap={2}>
                          <HStack
                            hAlign="between"
                            vAlign="center"
                            gap={2}
                            wrap="wrap"
                          >
                            <StackItem size="static">
                              <HStack gap={1} vAlign="center">
                                <StatusDot
                                  variant={isResolved ? 'success' : 'warning'}
                                  label={isResolved ? '已解决' : '待处理'}
                                />
                                <Text type="supporting" hasTabularNumbers>
                                  #{idx + 1} {isResolved ? '已解决' : '待处理'}
                                </Text>
                              </HStack>
                            </StackItem>
                            <Text type="code" maxLines={1}>
                              {item.selector}
                            </Text>
                          </HStack>
                          <Text type="body">{item.note}</Text>
                          <HStack gap={2} wrap="wrap">
                            <Button
                              label="按此意见修改"
                              size="sm"
                              variant="secondary"
                              isDisabled={project.revision_locked}
                              onClick={() => {
                                setReviseSelector(item.selector)
                                setReviseInstruction(item.note)
                                setReviseAnnotationId(item.id)
                                setDrawerTab('revise')
                              }}
                            />
                            <Button
                              label={isResolved ? '重开' : '标记已解决'}
                              size="sm"
                              variant="secondary"
                              isDisabled={project.revision_locked}
                              onClick={() =>
                                resolveAnnotationMutation.mutate({
                                  id: item.id,
                                  status: isResolved ? 'open' : 'resolved',
                                })
                              }
                            />
                            <IconButton
                              label="删除批注"
                              size="sm"
                              variant="ghost"
                              icon={<Icon icon={TrashIcon} size="sm" />}
                              isDisabled={project.revision_locked}
                              onClick={() =>
                                deleteAnnotationMutation.mutate(item.id)
                              }
                            />
                          </HStack>
                        </VStack>
                      </Card>
                    )
                  })}
                </VStack>
              )}
            </VStack>
          )}

          {drawerTab === 'revise' && (
            <VStack gap={3} id="proto-drawer-revise" role="tabpanel">
              <VStack gap={2}>
                <VStack gap={1}>
                  <Text type="body" weight="semibold">
                    按意见局部调整当前页
                  </Text>
                  <Text type="supporting">仅重绘当前页，完成后自动上锁。</Text>
                </VStack>
                {reviseSelector && (
                  <HStack hAlign="between" vAlign="center" gap={2}>
                    <Text type="supporting" maxLines={1}>
                      目标区域：{reviseSelector}
                    </Text>
                    <Button
                      label="清除区域"
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setReviseSelector('')
                        setReviseAnnotationId('')
                      }}
                    />
                  </HStack>
                )}
                <TextArea
                  label="修改意见"
                  value={reviseInstruction}
                  onChange={(value) => {
                    setReviseInstruction(value)
                    setReviseAnnotationId('')
                  }}
                  rows={3}
                  placeholder="例如：在表格中增加「剔除临期品箱数」列，右上角补充导出按钮"
                  isDisabled={busy || project.revision_locked}
                />
                <Button
                  label="预览改动并局部修改"
                  variant="primary"
                  size="sm"
                  width="100%"
                  isLoading={busy}
                  isDisabled={
                    busy ||
                    project.revision_locked ||
                    !reviseInstruction.trim() ||
                    !selectedPageId
                  }
                  onClick={() => {
                    if (!selectedPageItem) return
                    setPendingRevise({
                      kind: 'instruction',
                      pageId: selectedPageItem.id,
                      pageTitle: selectedPageItem.title,
                      selector: reviseSelector || undefined,
                      instruction: reviseInstruction.trim(),
                      annotationId: reviseAnnotationId || undefined,
                      isLocked: selectedPageItem.locked,
                    })
                  }}
                />
              </VStack>

              <Divider />

              <VStack gap={2}>
                <Text type="body" weight="semibold">
                  新增表单字段并反写需求清单
                </Text>
                <Selector
                  label="目标页面"
                  value={selectedPageId}
                  onChange={directory.setActivePageId}
                  options={directoryItems.map((item) => ({
                    value: item.id,
                    label: `${item.title}（${item.channelLabel}）`,
                  }))}
                />
                <Selector
                  label="同步反写到哪条需求"
                  value={selectedRow}
                  onChange={setRowId}
                  options={includedRows.map((row) => ({
                    value: row.id,
                    label: row.name,
                  }))}
                />
                <TextInput
                  label="新增或调整的字段名称"
                  value={fieldName}
                  onChange={setFieldName}
                  placeholder="例如：冷链温层、预计送达时间"
                  isDisabled={busy || project.revision_locked}
                />
                <TextInput
                  label="业务说明（选填）"
                  value={fieldNote}
                  onChange={setFieldNote}
                  placeholder="例如：下单时可选冷冻/冷藏"
                  isDisabled={busy || project.revision_locked}
                />
                <Selector
                  label="填写要求"
                  value={required}
                  onChange={setRequired}
                  options={[
                    { value: 'yes', label: '必填' },
                    { value: 'no', label: '选填' },
                  ]}
                />
                <Button
                  label="预览并反写清单"
                  variant="secondary"
                  size="sm"
                  width="100%"
                  isLoading={busy}
                  isDisabled={
                    busy ||
                    project.revision_locked ||
                    !fieldName.trim() ||
                    !selectedPageId ||
                    !selectedRow
                  }
                  onClick={() => {
                    if (!selectedPageItem) return
                    const req = includedRows.find((r) => r.id === selectedRow)
                    setPendingRevise({
                      kind: 'field',
                      pageId: selectedPageItem.id,
                      pageTitle: selectedPageItem.title,
                      requirementId: selectedRow,
                      requirementName: req?.name || selectedRow,
                      fieldName: fieldName.trim(),
                      fieldNote: fieldNote.trim(),
                      required: required === 'yes',
                      isLocked: selectedPageItem.locked,
                    })
                  }}
                />
              </VStack>
            </VStack>
          )}

          {drawerTab === 'generate' && (
            <PrototypeDrawerGenerateTab
              project={project}
              demoMode={demoMode}
              canConfigureAi={canConfigureAi}
              core={core}
              directory={directory}
              generation={generation}
              stage={stage}
              actions={actions}
              annotations={annotations}
              events={events}
              protoAgentSummary={protoAgentSummary}
            />
          )}
        </VStack>
      </VStack>
    </Drawer>
  )
}
