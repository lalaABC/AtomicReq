import { Button, HStack, Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Spinner } from '@astryxdesign/core/Spinner'
import { useQuery } from '@tanstack/react-query'
import { useRef } from 'react'
import { renderMermaidDiagramsForExport } from '../scope/mermaidExport'
import {
  type DocumentSection,
  type ExportAudience,
  fetchProjectExport,
} from '../scope/scopeApi'
import DocxPreviewCanvas from './DocxPreviewCanvas'

export function DocxPreviewPane({
  projectId,
  projectCode,
  versionId,
  audience,
  templateId,
  sections,
  canShare,
}: {
  projectId: string
  projectCode: string
  versionId?: string | null
  audience: ExportAudience
  templateId?: string
  sections?: DocumentSection[] | null
  canShare: boolean
}) {
  const sectionsRef = useRef(sections)
  sectionsRef.current = sections

  const previewQuery = useQuery({
    queryKey: [
      'docx-preview',
      projectId,
      versionId || 'latest',
      audience,
      templateId || 'default',
    ],
    enabled: canShare,
    staleTime: 5 * 60 * 1000,
    queryFn: async () => {
      const diagrams = await renderMermaidDiagramsForExport(sectionsRef.current)
      return fetchProjectExport(
        projectId,
        projectCode,
        'docx',
        audience,
        diagrams,
        templateId,
      )
    },
  })

  if (!canShare) {
    return (
      <VStack padding={4}>
        <Banner
          status="info"
          title="当前文档版本尚未就绪，生成当前版本后即可预览 Word 排版"
        />
      </VStack>
    )
  }

  if (previewQuery.isLoading) {
    return (
      <HStack hAlign="center" vAlign="center" gap={2} padding={6}>
        <Spinner size="md" />
        <Text type="supporting">正在按所选模板生成 Word 预览…</Text>
      </HStack>
    )
  }

  if (previewQuery.isError) {
    const message =
      previewQuery.error instanceof Error
        ? previewQuery.error.message
        : '无法生成 Word 预览，请重试。'
    return (
      <VStack gap={3} padding={4}>
        <Banner status="error" title={message} />
        <HStack>
          <Button
            size="sm"
            variant="secondary"
            label="重试预览"
            onClick={() => void previewQuery.refetch()}
          />
        </HStack>
      </VStack>
    )
  }

  if (!previewQuery.data) return null

  return (
    <DocxPreviewCanvas
      blob={previewQuery.data.blob}
      filename={previewQuery.data.filename}
    />
  )
}
