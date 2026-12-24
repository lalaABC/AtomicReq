import { Button, HStack } from '@astryxdesign/core'
import { navigate, projectHref } from '../../../shell/router'
import type { DocumentBlockerKind } from './scopeApi'

function scrollToTrackingSection(projectId: string) {
  const root = document.getElementById(`scope-document-${projectId}`)
  if (!root) return
  const headings = root.querySelectorAll('h1, h2, h3, h4')
  for (const heading of headings) {
    if (heading.textContent?.includes('需求追踪')) {
      heading.scrollIntoView({ behavior: 'smooth', block: 'start' })
      return
    }
  }
}

export function BlockerActions({
  projectId,
  blockerKind,
  hasPrototype,
  hasDocument,
}: {
  projectId: string
  blockerKind?: DocumentBlockerKind | null
  hasPrototype: boolean
  hasDocument: boolean
}) {
  if (!blockerKind) return null
  if (blockerKind === 'conflicts') {
    return (
      <HStack gap={2} wrap="wrap">
        {hasDocument && (
          <Button
            size="sm"
            variant="secondary"
            label="定位第 8 章核对"
            onClick={() => scrollToTrackingSection(projectId)}
          />
        )}
        {hasPrototype && (
          <Button
            size="sm"
            variant="ghost"
            label="查看页面原型"
            onClick={() => navigate(projectHref(projectId, 'proto'))}
          />
        )}
      </HStack>
    )
  }
  if (blockerKind === 'prototype_annotations') {
    return (
      <Button
        size="sm"
        variant="secondary"
        label="去处理原型批注"
        onClick={() => navigate(projectHref(projectId, 'proto'))}
      />
    )
  }
  const actionLabel =
    blockerKind === 'questions'
      ? '去处理必答问题'
      : blockerKind === 'readiness'
        ? '前往审查与评估'
        : '核对功能清单'
  return (
    <Button
      size="sm"
      variant="secondary"
      label={actionLabel}
      onClick={() => navigate(projectHref(projectId))}
    />
  )
}
