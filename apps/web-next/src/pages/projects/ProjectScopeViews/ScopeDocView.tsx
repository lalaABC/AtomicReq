import { Button, HStack, Icon, Text, VStack } from '@astryxdesign/core'
import {
  DropdownMenu,
  type DropdownMenuOption,
} from '@astryxdesign/core/DropdownMenu'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Selector } from '@astryxdesign/core/Selector'
import { Toolbar } from '@astryxdesign/core/Toolbar'
import {
  ArrowDownTrayIcon,
  ClipboardDocumentIcon,
  CodeBracketIcon,
  Cog6ToothIcon,
  DocumentTextIcon,
  TableCellsIcon,
} from '@heroicons/react/24/outline'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import { listDocTemplates } from '../../../api/docTemplates'
import { directoryHref, navigate } from '../../../shell/router'
import { DocumentGenerationControls } from '../scope/DocumentGenerationControls'
import { renderMermaidDiagramsForExport } from '../scope/mermaidExport'
import { ScopeDocumentView } from '../scope/ScopeDocumentView'
import {
  downloadProjectExport,
  type ExportAudience,
  type ExportFormat,
} from '../scope/scopeApi'
import { useScopeDocument } from '../scope/useScopeDocument'
import { DocxPreviewPane } from './DocxPreviewPane'
import { ScopeExportErrorBanner } from './ScopeExportErrorBanner'

export function ScopeDocView({
  project,
  demoMode,
  audience,
  onAudienceChange,
  onNoticeChange,
  exportError,
  onExportErrorChange,
}: {
  project: ProjectDetail
  demoMode: boolean
  audience: ExportAudience
  onAudienceChange: (value: ExportAudience) => void
  onNoticeChange: (value: string | null) => void
  exportError: string | null
  onExportErrorChange: (value: string | null) => void
}) {
  const documentScrollRef = useRef<HTMLElement | null>(null)
  const [docCopied, setDocCopied] = useState(false)
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(
    null,
  )
  const [viewMode, setViewMode] = useState<'web' | 'word'>('web')
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('')
  const templatesQuery = useQuery({
    queryKey: ['doc-templates'],
    queryFn: () => listDocTemplates(),
    enabled: !demoMode,
  })
  const templates = templatesQuery.data?.items ?? []
  const defaultTemplateId =
    templates.find((t) => t.doc_type === 'srs' && t.is_default)?.id ??
    templates[0]?.id ??
    ''
  const activeTemplateId = selectedTemplateId || defaultTemplateId
  const templateOptions = templates.map((t) => ({
    value: t.id,
    label: t.is_default ? `${t.name}（默认）` : t.name,
  }))
  const docAudience: ExportAudience = demoMode ? 'customer' : audience
  const state = useScopeDocument(project.id, docAudience, demoMode)
  const { preview, canShare, versionId } = state
  const shownVersion =
    versionId ??
    preview?.generation.display_version_id ??
    preview?.generation.version_id
  useEffect(() => {
    if (shownVersion) documentScrollRef.current?.scrollTo({ top: 0 })
  }, [shownVersion])
  const handleCopyDoc = async () => {
    if (!canShare) return
    const text = preview?.views.document?.copy_text
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      setDocCopied(true)
      window.setTimeout(() => setDocCopied(false), 1800)
    } catch {
      onExportErrorChange('未能访问剪贴板，可选择正文后手动复制。')
    }
  }

  const handleExport = async (
    format: ExportFormat,
    nextAudience: ExportAudience,
  ) => {
    if (format !== 'xlsx' && !canShare) return
    if (demoMode && nextAudience !== 'customer') return
    onExportErrorChange(null)
    onNoticeChange(null)
    setExportingFormat(format)
    try {
      const diagrams =
        format === 'docx'
          ? await renderMermaidDiagramsForExport(
              preview?.views.document?.sections,
            )
          : undefined
      const filename = await downloadProjectExport(
        project.id,
        project.code,
        format,
        nextAudience,
        diagrams,
        format === 'docx' ? activeTemplateId || undefined : undefined,
      )
      onNoticeChange(`已开始下载：${filename}`)
    } catch (err) {
      onExportErrorChange(
        err instanceof Error ? err.message : '文档导出失败，请稍后重试。',
      )
    } finally {
      setExportingFormat(null)
    }
  }
  const exportMenuItems: DropdownMenuOption[] = [
    {
      type: 'section',
      title: '客户交付版 · 仅总工时 / 人天',
      items: [
        {
          id: 'customer-docx',
          label: 'Word 方案书 (.docx)',
          icon: <Icon icon={DocumentTextIcon} size="sm" />,
          isDisabled: !canShare || exportingFormat !== null,
          onClick: () => void handleExport('docx', 'customer'),
        },
        {
          id: 'customer-xlsx',
          label: 'Excel 当前清单 (.xlsx)',
          icon: <Icon icon={TableCellsIcon} size="sm" />,
          isDisabled: exportingFormat !== null,
          onClick: () => void handleExport('xlsx', 'customer'),
        },
        {
          id: 'customer-md',
          label: 'Markdown 文档 (.md)',
          icon: <Icon icon={CodeBracketIcon} size="sm" />,
          isDisabled: !canShare || exportingFormat !== null,
          onClick: () => void handleExport('md', 'customer'),
        },
      ],
    },
    {
      type: 'section',
      title: '内部评审版 · 含五岗位工时明细',
      items: [
        {
          id: 'internal-docx',
          label: 'Word 方案书 (.docx)',
          icon: <Icon icon={DocumentTextIcon} size="sm" />,
          isDisabled: !canShare || exportingFormat !== null,
          onClick: () => void handleExport('docx', 'internal'),
        },
        {
          id: 'internal-xlsx',
          label: 'Excel 当前清单 (.xlsx)',
          icon: <Icon icon={TableCellsIcon} size="sm" />,
          isDisabled: exportingFormat !== null,
          onClick: () => void handleExport('xlsx', 'internal'),
        },
        {
          id: 'internal-md',
          label: 'Markdown 文档 (.md)',
          icon: <Icon icon={CodeBracketIcon} size="sm" />,
          isDisabled: !canShare || exportingFormat !== null,
          onClick: () => void handleExport('md', 'internal'),
        },
      ],
    },
  ]
  const exportMenu = (
    <DropdownMenu
      placement="below"
      alignment="end"
      items={
        // 对客演示只留客户交付版导出，避免内部五岗位工时从导出菜单泄露。
        demoMode
          ? exportMenuItems.filter(
              (item) =>
                !('title' in item) ||
                item.title === '客户交付版 · 仅总工时 / 人天',
            )
          : exportMenuItems
      }
      button={{
        label: '导出',
        variant: 'secondary',
        icon: <Icon icon={ArrowDownTrayIcon} size="sm" />,
        isLoading: exportingFormat !== null,
      }}
    />
  )
  return (
    <VStack gap={0} height="100%" style={{ minHeight: 0 }}>
      <Toolbar
        label="需求文档工具条"
        size="sm"
        gap={2}
        dividers={['bottom']}
        startContent={
          <HStack gap={2} vAlign="center" wrap="nowrap">
            {demoMode ? (
              <Text type="body" weight="semibold">
                客户交付版方案书预览
              </Text>
            ) : (
              <SegmentedControl
                label="文档受众"
                size="sm"
                value={audience}
                onChange={(value) => onAudienceChange(value as ExportAudience)}
              >
                <SegmentedControlItem value="customer" label="客户交付版" />
                <SegmentedControlItem value="internal" label="内部评审版" />
              </SegmentedControl>
            )}
            <SegmentedControl
              label="预览模式"
              size="sm"
              value={viewMode}
              onChange={(value) => setViewMode(value as 'web' | 'word')}
            >
              <SegmentedControlItem value="web" label="网页视图" />
              <SegmentedControlItem value="word" label="Word 预览" />
            </SegmentedControl>
          </HStack>
        }
        endContent={
          <HStack gap={2} vAlign="center" wrap="nowrap">
            {!demoMode && templateOptions.length > 0 && (
              <Selector
                label="导出模板"
                size="sm"
                value={activeTemplateId}
                onChange={(value) => setSelectedTemplateId(value)}
                options={templateOptions}
              />
            )}
            {!demoMode && (
              <Button
                label="管理模板"
                variant="ghost"
                size="sm"
                icon={<Icon icon={Cog6ToothIcon} size="sm" />}
                onClick={() => navigate(directoryHref('templates'))}
              />
            )}
            <Button
              label={docCopied ? '已复制' : '复制全文'}
              variant="ghost"
              size="sm"
              icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
              isDisabled={!canShare}
              onClick={() => void handleCopyDoc()}
            />
            {exportMenu}
          </HStack>
        }
      />
      {viewMode === 'word' ? (
        <VStack gap={0} style={{ flex: 1, minHeight: 0, overflow: 'hidden' }}>
          <DocxPreviewPane
            projectId={project.id}
            projectCode={project.code}
            versionId={shownVersion}
            audience={docAudience}
            templateId={activeTemplateId || undefined}
            sections={preview?.views.document?.sections}
            canShare={canShare}
          />
        </VStack>
      ) : (
        <VStack
          gap={3}
          padding={3}
          isScrollable
          ref={documentScrollRef}
          style={{ flex: 1, minHeight: 0 }}
        >
          {!demoMode && (
            <ScopeExportErrorBanner
              exportError={exportError}
              onExportErrorChange={onExportErrorChange}
            />
          )}
          <DocumentGenerationControls state={state} />
          {preview?.views.document &&
            !state.query.isError &&
            (demoMode ? canShare : true) && (
              <ScopeDocumentView
                key={shownVersion}
                preview={preview}
                showSummary={
                  !versionId && preview.generation.status === 'ready'
                }
                scrollContainerRef={documentScrollRef}
              />
            )}
        </VStack>
      )}
    </VStack>
  )
}
