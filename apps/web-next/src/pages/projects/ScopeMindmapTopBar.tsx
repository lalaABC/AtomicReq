import {
  HStack,
  Icon,
  IconButton,
  StackItem,
  StatusDot,
  Text,
  TextInput,
} from '@astryxdesign/core'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import {
  ArrowDownTrayIcon,
  ArrowsPointingInIcon,
  ArrowsPointingOutIcon,
  ChevronDoubleDownIcon,
  ChevronDoubleUpIcon,
  MagnifyingGlassIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
  PencilSquareIcon,
  ViewfinderCircleIcon,
} from '@heroicons/react/24/outline'
import type { Markmap } from 'markmap-view'
import type { RefObject } from 'react'
import type { ProjectDetail } from '../../api/client'
import { styles } from './scopeMindmapCanvasShared'
import type { MindmapMode, MindmapNodeMeta } from './scopeMindmapModel'

type ScopeMindmapTopBarProps = {
  project: ProjectDetail
  readOnly: boolean
  visibleFeaturesCount: number
  totalFeaturesCount: number
  mode: MindmapMode
  onModeChange: (mode: MindmapMode) => void
  keyword: string
  onKeywordChange: (keyword: string) => void
  showFullControls: boolean
  compact: boolean
  isFullscreen: boolean
  isLocked: boolean
  canRenameSelected: boolean
  selectedMeta: MindmapNodeMeta
  onStartRename: (target: MindmapNodeMeta) => void
  mmRef: RefObject<Markmap | null>
  expandLevel: number
  onToggleExpandLevel: () => void
  onExportSvg: () => void
  onOpenFullscreen?: () => void
  onCloseFullscreen?: () => void
}

export function ScopeMindmapTopBar({
  project,
  readOnly,
  visibleFeaturesCount,
  totalFeaturesCount,
  mode,
  onModeChange,
  keyword,
  onKeywordChange,
  showFullControls,
  compact,
  isFullscreen,
  isLocked,
  canRenameSelected,
  selectedMeta,
  onStartRename,
  mmRef,
  expandLevel,
  onToggleExpandLevel,
  onExportSvg,
  onOpenFullscreen,
  onCloseFullscreen,
}: ScopeMindmapTopBarProps) {
  return (
    <HStack
      gap={2}
      wrap="wrap"
      vAlign="center"
      hAlign="between"
      xstyle={styles.topBar}
    >
      <HStack gap={2} wrap="wrap" vAlign="center">
        {showFullControls && (
          <Text type="body" weight="semibold">
            结构导图
          </Text>
        )}
        <Text type="supporting" hasTabularNumbers>
          {visibleFeaturesCount} / {totalFeaturesCount} 项
        </Text>
        {project.revision_locked && !readOnly && (
          <HStack gap={1} vAlign="center">
            <StatusDot variant="warning" label="已锁版只读" />
            <Text type="supporting">已锁版只读</Text>
          </HStack>
        )}
        <SegmentedControl
          label="脑图分组方式"
          size="sm"
          value={mode}
          onChange={(val) => onModeChange(val as MindmapMode)}
        >
          <SegmentedControlItem value="page" label="按页面组织" />
          <SegmentedControlItem value="module" label="按业务模块" />
        </SegmentedControl>
        {(!compact || isFullscreen) && (
          <StackItem size="fill" xstyle={styles.searchFill}>
            <TextInput
              label="筛选脑图节点"
              isLabelHidden
              value={keyword}
              onChange={onKeywordChange}
              placeholder="筛选功能名、页面、功能块…"
              startIcon={MagnifyingGlassIcon}
              size="sm"
              width="100%"
            />
          </StackItem>
        )}
      </HStack>

      <HStack gap={1} wrap="nowrap" vAlign="center">
        {showFullControls && (
          <IconButton
            label="重命名 (F2)"
            size="sm"
            variant="ghost"
            icon={<Icon icon={PencilSquareIcon} size="sm" />}
            isDisabled={!canRenameSelected}
            tooltip={
              isLocked
                ? '项目已定稿锁版，暂不可重命名'
                : !selectedMeta.canRename
                  ? '请选中页面、功能块、模块或功能节点'
                  : '重命名当前选中节点 (F2 / 双击)'
            }
            onClick={() => onStartRename(selectedMeta)}
          />
        )}
        <IconButton
          label="放大"
          size="sm"
          variant="ghost"
          tooltip="放大画布"
          icon={<Icon icon={MagnifyingGlassPlusIcon} size="sm" />}
          onClick={() => void mmRef.current?.rescale(1.25)}
        />
        <IconButton
          label="缩小"
          size="sm"
          variant="ghost"
          tooltip="缩小画布"
          icon={<Icon icon={MagnifyingGlassMinusIcon} size="sm" />}
          onClick={() => void mmRef.current?.rescale(0.8)}
        />
        <IconButton
          label="自适应居中"
          size="sm"
          variant="ghost"
          tooltip="自适应居中"
          icon={<Icon icon={ViewfinderCircleIcon} size="sm" />}
          onClick={() => void mmRef.current?.fit()}
        />
        <IconButton
          label={expandLevel !== -1 ? '全部展开' : '收起至一级'}
          size="sm"
          variant="ghost"
          tooltip={expandLevel !== -1 ? '全部展开' : '收起至一级'}
          icon={
            <Icon
              icon={
                expandLevel !== -1 ? ChevronDoubleDownIcon : ChevronDoubleUpIcon
              }
              size="sm"
            />
          }
          onClick={onToggleExpandLevel}
        />
        {showFullControls && (
          <IconButton
            label="导出 SVG"
            size="sm"
            variant="ghost"
            tooltip="导出 SVG 矢量图"
            icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
            onClick={onExportSvg}
          />
        )}
        {!isFullscreen && onOpenFullscreen && (
          <IconButton
            label="全屏编辑"
            size="sm"
            variant="ghost"
            tooltip="全屏编辑脑图"
            icon={<Icon icon={ArrowsPointingOutIcon} size="sm" />}
            onClick={onOpenFullscreen}
          />
        )}
        {isFullscreen && onCloseFullscreen && (
          <IconButton
            label="退出全屏"
            size="sm"
            variant="ghost"
            tooltip="退出全屏"
            icon={<Icon icon={ArrowsPointingInIcon} size="sm" />}
            onClick={onCloseFullscreen}
          />
        )}
      </HStack>
    </HStack>
  )
}
