import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  HStack,
  Icon,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { ClipboardDocumentIcon } from '@heroicons/react/24/outline'
import { useCallback, useMemo, useState } from 'react'
import type { DocTemplateVariable } from '../../api/docTemplates'

export function DocTemplateVariablesDialog({
  open,
  variables,
  onClose,
}: {
  open: boolean
  variables: DocTemplateVariable[]
  onClose: () => void
}) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null)

  const handleCopy = useCallback(async (name: string) => {
    const snippet = `{{ ${name} }}`
    try {
      await navigator.clipboard.writeText(snippet)
      setCopiedKey(name)
      window.setTimeout(() => setCopiedKey(null), 1500)
    } catch {
      // 忽略剪贴板权限异常
    }
  }, [])

  const columns: TableColumn<DocTemplateVariable>[] = useMemo(
    () => [
      {
        key: 'name',
        header: '占位符',
        width: proportional(1, { minWidth: 180 }),
        renderCell: (row) => <Token size="sm" label={`{{ ${row.name} }}`} />,
      },
      {
        key: 'description',
        header: '含义',
        width: proportional(2, { minWidth: 220 }),
        renderCell: (row) => <Text type="supporting">{row.description}</Text>,
      },
      {
        key: 'action',
        header: '操作',
        width: pixel(96),
        align: 'end',
        renderCell: (row) => (
          <Button
            size="sm"
            variant="ghost"
            label={copiedKey === row.name ? '已复制' : '复制'}
            icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
            onClick={() => void handleCopy(row.name)}
          />
        ),
      },
    ],
    [copiedKey, handleCopy],
  )

  return (
    <Dialog
      isOpen={open}
      onOpenChange={(next) => {
        if (!next) onClose()
      }}
    >
      <DialogHeader
        title="模板占位符说明"
        onOpenChange={(next) => {
          if (!next) onClose()
        }}
      />
      <VStack gap={3}>
        <Banner
          status="info"
          title="在 Word 中直接粘贴占位符即可，上传时会自动校验语法"
        />
        <Table
          data={variables}
          columns={columns}
          density="compact"
          idKey="name"
        />
        <HStack hAlign="end">
          <Button variant="secondary" label="关闭" onClick={onClose} />
        </HStack>
      </VStack>
    </Dialog>
  )
}
