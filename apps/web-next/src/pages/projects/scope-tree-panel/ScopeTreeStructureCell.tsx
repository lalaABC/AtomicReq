import { HStack, StatusDot, Text, VStack } from '@astryxdesign/core'
import type { ReactNode } from 'react'
import { originBadgeMetaByKey } from '../agent-panel/helpers'
import type { ScopeNode } from '../scopeTreeModel'
import { layerLabel, layerSourceLabel } from './labels'
import { treeStyles } from './styles'

type Props = {
  node: ScopeNode
  demoMode: boolean
  hideOrigin: boolean
  onOpenRequirement: (id: string) => void
}

export function ScopeTreeStructureCell({
  node,
  demoMode,
  hideOrigin,
  onOpenRequirement,
}: Props) {
  const renderClosure = (node: ScopeNode): ReactNode => {
    if (node.kind === 'page') {
      const page = node.page
      if (!page || page.backendDependencies.length === 0) {
        return null
      }
      return (
        <VStack gap={1}>
          <Text type="supporting" maxLines={2} wordBreak="break-word">
            后端依赖：{page.backendDependencies.join('、')}
          </Text>
          {page.unresolvedBackendDependencies.length > 0 && (
            <HStack gap={1} vAlign="center" wrap="wrap">
              <StatusDot variant="warning" label="闭环缺口" />
              <Text type="supporting" maxLines={2} wordBreak="break-word">
                清单里没有：{page.unresolvedBackendDependencies.join('、')}
              </Text>
            </HStack>
          )}
        </VStack>
      )
    }
    if (node.kind === 'backend') {
      return (
        <Text type="supporting" maxLines={1}>
          不归属任何端，按模块归集
        </Text>
      )
    }
    if (node.kind === 'feature') {
      const row = node.feature
      if (!row) return null
      const showLayer = row.layer !== 'unknown'
      const showBackendRefs = row.layer === 'backend'
      const showDeps =
        row.layer !== 'backend' && row.backendDependencies.length > 0
      if (!showLayer && !showBackendRefs && !showDeps) return null
      return (
        <VStack gap={1}>
          {showLayer && (
            <HStack gap={1} vAlign="center" wrap="wrap">
              <Text type="supporting">{layerLabel(row.layer)}</Text>
              {!demoMode && row.layerSource === 'manual' && (
                <Text type="supporting">
                  · {layerSourceLabel(row.layerSource)}
                </Text>
              )}
            </HStack>
          )}
          {showBackendRefs ? (
            <Text type="supporting" maxLines={2} wordBreak="break-word">
              {row.referencedByPages.length > 0
                ? `被 ${row.referencedByPages.length} 个页面调用：${row.referencedByPages.join('、')}`
                : '暂无页面声明依赖它'}
            </Text>
          ) : (
            showDeps && (
              <Text type="supporting" maxLines={2} wordBreak="break-word">
                依赖后端：{row.backendDependencies.join('、')}
              </Text>
            )
          )}
        </VStack>
      )
    }
    return null
  }

  if (node.kind === 'channel') {
    return (
      <HStack
        gap={2}
        vAlign="center"
        wrap="wrap"
        style={{ flex: 1, minWidth: 0 }}
      >
        <Text type="body" weight="semibold" wordBreak="break-word">
          {node.name}
        </Text>
        <Text type="supporting" hasTabularNumbers style={{ flexShrink: 0 }}>
          {node.pageCount} 个页面 · {node.featureCount} 项功能
        </Text>
      </HStack>
    )
  }
  if (node.kind === 'module') {
    return (
      <HStack
        gap={2}
        vAlign="center"
        wrap="wrap"
        style={{ flex: 1, minWidth: 0 }}
      >
        <Text type="body" weight="semibold" wordBreak="break-word">
          {node.name}
        </Text>
        <Text type="supporting" hasTabularNumbers style={{ flexShrink: 0 }}>
          {node.pageCount > 0
            ? `${node.pageCount} 个页面 · ${node.featureCount} 项功能`
            : `${node.featureCount} 项后端功能`}
        </Text>
      </HStack>
    )
  }
  if (node.kind === 'backend') {
    return (
      <HStack
        gap={2}
        vAlign="center"
        wrap="wrap"
        style={{ flex: 1, minWidth: 0 }}
      >
        <Text type="body" weight="semibold" wordBreak="break-word">
          {node.name}
        </Text>
        <Text type="supporting" hasTabularNumbers style={{ flexShrink: 0 }}>
          {node.featureCount}
          {demoMode ? ' 项' : ' 项 · 跨端复用'}
        </Text>
      </HStack>
    )
  }
  if (node.kind === 'page') {
    const page = node.page
    if (!page) return null
    return (
      <VStack gap={1} style={{ flex: 1, minWidth: 0 }}>
        <HStack
          gap={2}
          vAlign="center"
          wrap="wrap"
          width="100%"
          style={{ minWidth: 0 }}
        >
          <Text
            type="supporting"
            weight="semibold"
            hasTabularNumbers
            style={{ flexShrink: 0 }}
          >
            {page.pageCode}
          </Text>
          <Text
            type="body"
            weight="semibold"
            wordBreak="break-word"
            style={{ minWidth: 0 }}
          >
            {page.name}
          </Text>
          <Text type="supporting" hasTabularNumbers style={{ flexShrink: 0 }}>
            {node.featureCount} 项功能
          </Text>
          {page.isCustom && (
            <Text type="supporting" style={{ flexShrink: 0 }}>
              自定义页
            </Text>
          )}
          {!demoMode && (
            <Text
              type="supporting"
              color={page.includeInPrototype ? 'accent' : 'secondary'}
              style={{ flexShrink: 0 }}
            >
              {page.includeInPrototype ? '纳入绘制' : '跳过画图'}
            </Text>
          )}
        </HStack>
        {page.description && (
          <Text type="supporting" wordBreak="break-word">
            {page.description}
          </Text>
        )}
        {!demoMode && renderClosure(node)}
      </VStack>
    )
  }

  const row = node.feature
  if (!row) return null
  const origin = originBadgeMetaByKey(row.originKey)
  const requirement = row.requirement
  const open = requirement ? () => onOpenRequirement(requirement.id) : undefined
  return (
    <VStack gap={1} style={{ flex: 1, minWidth: 0 }}>
      <HStack
        gap={1}
        vAlign="center"
        wrap="wrap"
        style={{
          flex: 1,
          minWidth: 0,
          cursor: open ? 'pointer' : undefined,
        }}
        onClick={open}
      >
        {row.code && (
          <Text type="supporting" hasTabularNumbers style={{ flexShrink: 0 }}>
            {row.code}
          </Text>
        )}
        <Text
          type="body"
          weight="semibold"
          wordBreak="break-word"
          style={{ minWidth: 0 }}
        >
          {row.name}
        </Text>
        {!demoMode && row.status === 'draft' && (
          <HStack gap={1} vAlign="center" style={{ flexShrink: 0 }}>
            <StatusDot variant="neutral" label="待确认" />
            <Text type="supporting">待确认</Text>
          </HStack>
        )}
        {!hideOrigin && row.originKey !== 'standard' && (
          <Text type="supporting" style={{ flexShrink: 0 }}>
            {origin.label}
          </Text>
        )}
        {!demoMode && row.missingSlots.length > 0 && (
          <HStack gap={0} vAlign="center" xstyle={treeStyles.softWarningPill}>
            <Text type="supporting" hasTabularNumbers>
              待补 {row.missingSlots.length}
            </Text>
          </HStack>
        )}
      </HStack>
      {!demoMode && renderClosure(node)}
    </VStack>
  )
}
