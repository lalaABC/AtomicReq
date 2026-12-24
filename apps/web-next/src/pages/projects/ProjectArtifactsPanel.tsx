import {
  Button,
  Heading,
  HStack,
  Spinner,
  Table,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import {
  type ArtifactItem,
  downloadExportArtifact,
  listProjectArtifacts,
  openPrototypePreview,
} from '../../api/client'
import { ProjectArtifactDownloadCell } from './ProjectArtifactDownloadCell'
import { formatDateTime } from './projectMeta'

function cellText(value: ArtifactItem[keyof ArtifactItem] | undefined): string {
  if (value === undefined || value === null || value === '') return '—'
  return String(value)
}

/** 库里存的是英文枚举值，界面一律显示中文。 */
const VALUE_LABELS: Record<string, string> = {
  draft: '草稿',
  generating: '生成中',
  ready: '就绪',
  failed: '失败',
  archived: '已归档',
  queued: '排队中',
  processing: '生成中',
  completed: '已完成',
  published: '已发布',
  fact: '事实',
  decision: '决策',
  preference: '偏好',
  pending: '待确认',
  active: '已生效',
  rejected: '已驳回',
  superseded: '已取代',
  withdrawn: '已撤回',
  reuse: '标准复用',
  variant: '微调变体',
  greenfield: '库外共创',
  included: '已纳入',
  excluded: '已排除',
  agent: '智能体装配',
  manual: '人工登记',
  system: '系统写入',
  human: '人工确认',
  ai: 'AI 提议',
  question: '问答补录',
  candidate_reject: '驳回补录',
  submitted: '已提交',
  pending_approval: '待批准',
  approved: '已批准',
  generated_draft: '待评审草稿',
  parsing: '解析中',
  proposing: '装配中',
  review_required: '待复核',
  pending_review: '待审批',
  proposed: '计划待批准',
  running: '执行中',
  confirmed: '已确认',
}

/** 原始资料名称只显示文件名或相对路径，绝对路径只取末段。 */
function displayPath(value: string): string {
  const absolute = value.startsWith('/') || /^[A-Za-z]:[\\/]/.test(value)
  if (!absolute) return value
  return value.split(/[\\/]/).filter(Boolean).pop() ?? value
}

function primaryText(item: ArtifactItem): string {
  return (
    item.name ||
    item.title ||
    item.code ||
    (item.path ? displayPath(item.path) : '') ||
    item.template ||
    item.id
  )
}

/** 技术值（文件格式、版本号、优先级等）保持原样，不做翻译。 */
const RAW_KEYS = new Set([
  'kind',
  'format',
  'doc_type',
  'priority',
  'version',
  'mode',
  'code',
  'path',
  'name',
  'title',
  'template',
  'content',
])

function labelOf(key: string, value: unknown): string {
  const text = cellText(value as ArtifactItem[keyof ArtifactItem])
  if (RAW_KEYS.has(key)) return text
  return VALUE_LABELS[text] ?? text
}

function humanSize(bytes: number | undefined): string {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function metaCol(
  key: string,
  header: string,
  width: TableColumn<ArtifactItem>['width'] = pixel(112),
): TableColumn<ArtifactItem> {
  return {
    key,
    header,
    width,
    renderCell: (item) => (
      <Text type="supporting">
        {labelOf(key, item[key as keyof ArtifactItem])}
      </Text>
    ),
  }
}

function timeCol(key: string, header: string): TableColumn<ArtifactItem> {
  return {
    key,
    header,
    width: pixel(136),
    renderCell: (item) => (
      <Text type="supporting" hasTabularNumbers>
        {item[key as keyof ArtifactItem]
          ? formatDateTime(item[key as keyof ArtifactItem] as string)
          : '—'}
      </Text>
    ),
  }
}

type ArtifactActions = {
  openPreview: (prototypeId: string) => void
  download: (item: ArtifactItem) => void
  downloadingId: string | null
}

function columnsFor(
  key: string,
  actions: ArtifactActions,
): TableColumn<ArtifactItem>[] {
  const primary: TableColumn<ArtifactItem> = {
    key: 'primary',
    header: '名称',
    width: proportional(3, { minWidth: 200 }),
    renderCell: (item) => <Text type="body">{primaryText(item)}</Text>,
  }
  switch (key) {
    case 'prototypes':
      return [
        primary,
        metaCol('status', '状态', pixel(96)),
        {
          key: 'page_count',
          header: '页面数',
          width: pixel(80),
          renderCell: (item) => (
            <Text type="supporting" hasTabularNumbers>
              {cellText(item.page_count)}
            </Text>
          ),
        },
        timeCol('updated_at', '更新时间'),
        {
          key: 'actions',
          header: '操作',
          width: pixel(96),
          renderCell: (item) => (
            <Button
              label="预览"
              size="sm"
              variant="ghost"
              onClick={() => actions.openPreview(item.id)}
            />
          ),
        },
      ]
    case 'exports':
      return [
        {
          key: 'file_name',
          header: '文件',
          width: proportional(3, { minWidth: 220 }),
          renderCell: (item) => (
            <Text type="body">{item.file_path?.split('/').pop() ?? '—'}</Text>
          ),
        },
        metaCol('format', '格式', pixel(72)),
        metaCol('status', '状态', pixel(96)),
        timeCol('created_at', '生成时间'),
        {
          key: 'actions',
          header: '操作',
          width: pixel(96),
          renderCell: (item) => (
            <ProjectArtifactDownloadCell
              available={item.available}
              downloading={actions.downloadingId === item.id}
              onDownload={() => actions.download(item)}
            />
          ),
        },
      ]
    case 'documents':
      return [
        metaCol('template', '模板', pixel(140)),
        metaCol('content_version', '内容版本', pixel(96)),
        metaCol('status', '状态', pixel(96)),
        timeCol('created_at', '创建时间'),
      ]
    case 'memory':
      return [
        {
          key: 'content',
          header: '内容',
          width: proportional(3, { minWidth: 280 }),
          renderCell: (item) => (
            <Text type="body" style={{ whiteSpace: 'pre-wrap' }}>
              {cellText(item.content)}
            </Text>
          ),
        },
        metaCol('category', '类别', pixel(80)),
        metaCol('status', '状态', pixel(96)),
        timeCol('updated_at', '时间'),
      ]
    case 'requirements':
      return [
        primary,
        metaCol('origin', '来源', pixel(96)),
        metaCol('status', '状态', pixel(96)),
        metaCol('priority', '优先级', pixel(72)),
      ]
    case 'flows':
      return [
        primary,
        metaCol('source', '来源', pixel(96)),
        metaCol('status', '状态', pixel(96)),
        timeCol('updated_at', '更新时间'),
      ]
    case 'reviews':
      return [
        {
          key: 'version',
          header: '版本',
          width: pixel(72),
          renderCell: (item) => (
            <Text type="supporting" hasTabularNumbers>
              {item.version ? `R${item.version}` : '—'}
            </Text>
          ),
        },
        metaCol('status', '状态', pixel(112)),
        timeCol('created_at', '创建时间'),
      ]
    case 'baselines':
      return [
        metaCol('kind', '类型', pixel(72)),
        metaCol('version', '版本', pixel(96)),
        timeCol('created_at', '创建时间'),
      ]
    case 'testcases':
      return [
        primary,
        metaCol('priority', '优先级', pixel(72)),
        metaCol('review_status', '评审状态', pixel(112)),
      ]
    case 'sources':
      return [
        primary,
        metaCol('doc_type', '类型', pixel(80)),
        {
          key: 'size_bytes',
          header: '大小',
          width: pixel(96),
          renderCell: (item) => (
            <Text type="supporting" hasTabularNumbers>
              {humanSize(item.size_bytes)}
            </Text>
          ),
        },
        timeCol('created_at', '导入时间'),
      ]
    case 'runs':
      return [
        {
          key: 'kind',
          header: '类型',
          width: pixel(96),
          renderCell: (item) => (
            <Text type="supporting">
              {item.kind === 'prototype'
                ? '原型生成'
                : item.kind === 'assembly'
                  ? '需求装配'
                  : cellText(item.kind)}
            </Text>
          ),
        },
        metaCol('mode', '模式', pixel(96)),
        metaCol('status', '状态', pixel(96)),
        timeCol('created_at', '时间'),
      ]
    default:
      return [primary, metaCol('status', '状态'), timeCol('created_at', '时间')]
  }
}

export function ProjectArtifactsPanel({ projectId }: { projectId: string }) {
  const query = useQuery({
    queryKey: ['project-artifacts', projectId],
    queryFn: () => listProjectArtifacts(projectId),
  })
  const [notice, setNotice] = useState('')
  const [downloadingId, setDownloadingId] = useState<string | null>(null)

  const openPreview = (prototypeId: string) => {
    void openPrototypePreview(prototypeId)
      .then((preview) => {
        window.open(preview.viewerUrl, '_blank', 'noopener')
        setNotice('')
      })
      .catch(() => setNotice('预览会话创建失败，请稍后重试'))
  }

  const download = (item: ArtifactItem) => {
    setDownloadingId(item.id)
    setNotice('')
    downloadExportArtifact(item)
      .then(() => setDownloadingId(null))
      .catch(() => {
        setDownloadingId(null)
        setNotice('导出包下载失败，请稍后重试')
      })
  }

  if (query.isPending) {
    return (
      <HStack hAlign="center" padding={10}>
        <Spinner label="正在读取项目产物目录…" />
      </HStack>
    )
  }

  if (query.isError) {
    return (
      <Banner
        status="error"
        title="产物目录读取失败"
        description={
          query.error instanceof Error ? query.error.message : '请稍后重试'
        }
        endContent={
          <Button
            label="重试"
            size="sm"
            variant="ghost"
            isLoading={query.isFetching}
            onClick={() => void query.refetch()}
          />
        }
      />
    )
  }

  return (
    <VStack gap={4} padding={3} isScrollable style={{ flex: 1, minHeight: 0 }}>
      {notice ? <Banner status="warning" title={notice} /> : undefined}
      {query.data.categories.map((category) => (
        <VStack key={category.key} gap={2}>
          <HStack hAlign="between" vAlign="center">
            <Heading level={3}>{category.label}</Heading>
            <Text type="supporting" hasTabularNumbers>
              共 {category.count} 条
            </Text>
          </HStack>
          {category.count > 0 ? (
            <Table
              idKey="id"
              density="compact"
              textOverflow="wrap"
              data={category.items}
              columns={columnsFor(category.key, {
                openPreview,
                download,
                downloadingId,
              })}
              aria-label={`${category.label}清单`}
            />
          ) : (
            <Text type="supporting">暂无</Text>
          )}
        </VStack>
      ))}
    </VStack>
  )
}
