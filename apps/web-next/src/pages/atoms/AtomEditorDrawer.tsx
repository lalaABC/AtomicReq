import { HStack, Spinner } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Layout, LayoutContent } from '@astryxdesign/core/Layout'
import { useQuery } from '@tanstack/react-query'
import { request } from '../../api/client'
import { AtomEditorForm } from './atom-editor-drawer/AtomEditorForm'
import type { FullAtomDetail } from './atom-editor-drawer/types'

type Props = {
  isOpen: boolean
  atomId: string | null
  suggestedSequence?: number
  onClose: () => void
  onSaved: (atomId: string) => void
}

export function AtomEditorDrawer({
  isOpen,
  atomId,
  suggestedSequence = 1,
  onClose,
  onSaved,
}: Props) {
  const isEdit = Boolean(atomId)

  const detailQuery = useQuery({
    queryKey: ['atom-editor-detail', atomId],
    queryFn: () =>
      request<FullAtomDetail>(`/atoms/${encodeURIComponent(atomId as string)}`),
    enabled: isOpen && isEdit,
  })

  const existing = detailQuery.data
  const currentVersion = existing?.current_version ?? null
  const isEditingDraft = Boolean(
    isEdit &&
      currentVersion &&
      (currentVersion.status === 'draft' || currentVersion.status === 'review'),
  )

  const drawerTitle = !isEdit
    ? '新建标准功能'
    : isEditingDraft
      ? `编辑草稿 · ${existing?.code ?? ''}`
      : `派生新版本 · ${existing?.code ?? ''}`

  const formKey = isEdit
    ? `edit-${atomId}-${existing?.current_version?.id ?? 'loading'}-${existing?.current_version?.content_hash ?? ''}`
    : `create-${suggestedSequence}`

  return (
    <Drawer
      isOpen={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      label={drawerTitle}
      width={720}
    >
      <Layout
        header={
          <DrawerHeader
            title={drawerTitle}
            onOpenChange={(open) => {
              if (!open) onClose()
            }}
          />
        }
        content={
          <LayoutContent>
            {isEdit && detailQuery.isLoading ? (
              <HStack hAlign="center" padding={6}>
                <Spinner label="正在加载标准功能数据…" />
              </HStack>
            ) : isEdit && detailQuery.error ? (
              <Banner
                status="error"
                title="加载标准功能失败"
                description={
                  detailQuery.error instanceof Error
                    ? detailQuery.error.message
                    : '请稍后重试'
                }
              />
            ) : !isOpen ? null : isEdit && !existing ? null : (
              <AtomEditorForm
                key={formKey}
                isEdit={isEdit}
                atomId={atomId}
                existing={existing}
                suggestedSequence={suggestedSequence}
                onClose={onClose}
                onSaved={onSaved}
              />
            )}
          </LayoutContent>
        }
      />
    </Drawer>
  )
}
