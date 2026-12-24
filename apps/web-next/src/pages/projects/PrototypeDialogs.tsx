import { Button, HStack, Icon, Text, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { ArrowDownTrayIcon } from '@heroicons/react/24/outline'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeAnnotationsState } from './usePrototypeAnnotations'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeCoreState } from './usePrototypePanelCore'

type Props = {
  core: PrototypeCoreState
  actions: PrototypeGenerationActions
  annotations: PrototypeAnnotationsState
}

export function PrototypeDialogs({ core, actions, annotations }: Props) {
  const {
    pendingGenerate,
    setPendingGenerate,
    zipDialogOpen,
    setZipDialogOpen,
    downloadingZip,
    handleDownloadZip,
  } = core
  const { pendingRevise, setPendingRevise } = core
  const { runGenerationPayload } = actions
  const { executeConfirmedRevise } = annotations

  return (
    <>
      {/* 弹窗 1：局部修改确认预览（含自动加精修锁说明） */}
      <Dialog
        isOpen={pendingRevise !== null}
        onOpenChange={(open) => {
          if (!open) setPendingRevise(null)
        }}
        purpose="info"
        padding={4}
        width={520}
      >
        <VStack gap={3}>
          <DialogHeader
            title="确认局部修改并同步保护"
            subtitle="重绘后自动加精修锁，防止被批量刷新覆盖"
            onOpenChange={(open) => {
              if (!open) setPendingRevise(null)
            }}
          />
          {pendingRevise && (
            <VStack gap={2} padding={3} xstyle={protoStyles.summaryBox}>
              <Text type="body">
                <strong>目标页面：</strong>
                {pendingRevise.pageTitle}（{pendingRevise.pageId}）
              </Text>
              {pendingRevise.kind === 'instruction' ? (
                <>
                  {pendingRevise.selector && (
                    <Text type="supporting">
                      <strong>定位区域：</strong>
                      {pendingRevise.selector}
                    </Text>
                  )}
                  <Text type="body">
                    <strong>修改说明：</strong>
                    {pendingRevise.instruction}
                  </Text>
                </>
              ) : (
                <>
                  <Text type="body">
                    <strong>同步需求：</strong>
                    {pendingRevise.requirementName}
                  </Text>
                  <Text type="body">
                    <strong>新增字段：</strong>
                    {pendingRevise.fieldName}（
                    {pendingRevise.required ? '必填' : '选填'}）
                  </Text>
                  {pendingRevise.fieldNote && (
                    <Text type="supporting">
                      <strong>业务说明：</strong>
                      {pendingRevise.fieldNote}
                    </Text>
                  )}
                </>
              )}
              {pendingRevise.isLocked && (
                <Text type="supporting">
                  已加精修锁，将临时解锁后重新上锁。
                </Text>
              )}
            </VStack>
          )}
          <HStack hAlign="end" gap={2}>
            <Button
              label="取消"
              variant="ghost"
              onClick={() => setPendingRevise(null)}
            />
            <Button
              label="确认修改并自动加锁"
              variant="primary"
              onClick={() => void executeConfirmedRevise()}
            />
          </HStack>
        </VStack>
      </Dialog>

      {/* 弹窗 2：防覆盖保护确认（碰到已加精修锁页面时弹出） */}
      <Dialog
        isOpen={pendingGenerate !== null}
        onOpenChange={(open) => {
          if (!open) setPendingGenerate(null)
        }}
        purpose="info"
        padding={4}
        width={520}
      >
        <VStack gap={3}>
          <DialogHeader
            title="防覆盖保护提醒"
            subtitle="范围含已加精修锁页面，请选择处理方式"
            onOpenChange={(open) => {
              if (!open) setPendingGenerate(null)
            }}
          />
          {pendingGenerate && (
            <VStack gap={2} padding={3} xstyle={protoStyles.summaryBox}>
              <Text type="body">
                <strong>
                  已加精修锁页面（{pendingGenerate.lockedIds.length} 页）：
                </strong>
                {pendingGenerate.lockedIds.join('、')}
              </Text>
              <Text type="supporting">推荐保留已精修页，仅刷新未锁页面。</Text>
            </VStack>
          )}
          <HStack hAlign="end" gap={2} wrap="wrap">
            <Button
              label="取消"
              variant="ghost"
              onClick={() => setPendingGenerate(null)}
            />
            {pendingGenerate &&
              pendingGenerate.pageIds.length >
                pendingGenerate.lockedIds.length && (
                <Button
                  label="保留已锁页，仅刷新其余页（推荐）"
                  variant="primary"
                  onClick={() =>
                    void runGenerationPayload(pendingGenerate, 'skipLocked')
                  }
                />
              )}
            {pendingGenerate && (
              <Button
                label="解锁并覆盖重画全部"
                variant="secondary"
                onClick={() =>
                  void runGenerationPayload(pendingGenerate, 'overwriteAll')
                }
              />
            )}
          </HStack>
        </VStack>
      </Dialog>

      {/* 弹窗 3：离线 ZIP 下载确认 */}
      <Dialog
        isOpen={zipDialogOpen}
        onOpenChange={setZipDialogOpen}
        purpose="info"
        padding={4}
        width={460}
      >
        <VStack gap={3}>
          <DialogHeader
            title="下载离线可点击演示原型 (.zip)"
            onOpenChange={setZipDialogOpen}
          />
          <Text type="body">
            解压后双击 <code>index.html</code> 即可离线演示。
          </Text>
          <HStack hAlign="end" gap={2}>
            <Button
              label="取消"
              variant="secondary"
              onClick={() => setZipDialogOpen(false)}
            />
            <Button
              label="立即打包下载"
              variant="primary"
              icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
              isLoading={downloadingZip}
              onClick={() => void handleDownloadZip()}
            />
          </HStack>
        </VStack>
      </Dialog>
    </>
  )
}
