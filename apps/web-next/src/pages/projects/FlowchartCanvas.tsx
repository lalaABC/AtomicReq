import {
  Button,
  Card,
  HStack,
  Icon,
  Spinner,
  StackItem,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { IconButton } from '@astryxdesign/core/IconButton'
import {
  colorVars,
  radiusVars,
  spacingVars,
} from '@astryxdesign/core/theme/tokens.stylex'
import {
  ArrowDownTrayIcon,
  ArrowsPointingInIcon,
  ArrowsPointingOutIcon,
  ArrowsRightLeftIcon,
  ArrowsUpDownIcon,
  CheckIcon,
  ClipboardDocumentIcon,
} from '@heroicons/react/24/outline'
import * as stylex from '@stylexjs/stylex'
import mermaid from 'mermaid'
import { type JSX, useEffect, useId, useMemo, useRef, useState } from 'react'
import { buildMermaidFlowchart, type FlowchartStep } from './flowchartParser'

let mermaidInitialized = false

function ensureMermaidInitialized() {
  if (mermaidInitialized) return
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    theme: 'base',
    themeVariables: {
      fontFamily: 'inherit',
      fontSize: '13px',
      primaryColor: '#eff6ff',
      primaryBorderColor: '#2563eb',
      primaryTextColor: '#1e3a8a',
      lineColor: '#64748b',
      secondaryColor: '#fffbeb',
      tertiaryColor: '#fef2f2',
    },
    flowchart: {
      curve: 'basis',
      htmlLabels: true,
      nodeSpacing: 36,
      rankSpacing: 44,
      useMaxWidth: false,
    },
  })
  mermaidInitialized = true
}

const styles = stylex.create({
  canvasCard: {
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
  },
  hintStrip: {
    backgroundColor: colorVars['--color-background-muted'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    borderRadius: radiusVars['--radius-element'],
    paddingInline: spacingVars['--spacing-3'],
    paddingBlock: spacingVars['--spacing-1-5'],
  },
  legendSwatch: {
    width: '10px',
    height: '10px',
    borderRadius: '2px',
    borderWidth: '1.5px',
    borderStyle: 'solid',
  },
  swatchStart: {
    backgroundColor: colorVars['--color-background-green'],
    borderColor: colorVars['--color-border-green'],
    borderRadius: '9999px',
  },
  swatchNormal: {
    backgroundColor: colorVars['--color-background-blue'],
    borderColor: colorVars['--color-border-blue'],
  },
  swatchDecision: {
    backgroundColor: colorVars['--color-background-yellow'],
    borderColor: colorVars['--color-border-yellow'],
  },
  swatchException: {
    backgroundColor: colorVars['--color-background-red'],
    borderColor: colorVars['--color-border-red'],
    borderStyle: 'dashed',
  },
  svgStage: {
    width: '100%',
    minWidth: 0,
    overflow: 'auto',
    backgroundColor: colorVars['--color-background-card'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    borderRadius: radiusVars['--radius-element'],
    padding: spacingVars['--spacing-3'],
  },
  svgStageCompact: {
    minHeight: '132px',
    maxHeight: '360px',
  },
  svgStageRegular: {
    minHeight: '180px',
    maxHeight: '500px',
  },
  svgStageFullscreen: {
    minHeight: '320px',
    maxHeight: '70dvh',
  },
  fallbackStepCard: {
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border-emphasized'],
    borderRadius: radiusVars['--radius-element'],
    backgroundColor: colorVars['--color-background-card'],
    paddingInline: spacingVars['--spacing-3'],
    paddingBlock: spacingVars['--spacing-1-5'],
  },
})

export type FlowchartCanvasProps = {
  title: string
  steps: FlowchartStep[]
  mermaidCode?: string
  badgeLabel?: string
  subtitle?: string
  compact?: boolean
  defaultDirection?: 'LR' | 'TD'
}

type FlowchartWorkspaceProps = {
  title: string
  steps: FlowchartStep[]
  rawMermaidCode?: string
  badgeLabel?: string
  subtitle?: string
  compact: boolean
  isFullscreen: boolean
  direction: 'LR' | 'TD'
  onDirectionChange: (direction: 'LR' | 'TD') => void
  onOpenFullscreen?: () => void
  onCloseFullscreen?: () => void
}

function FlowchartWorkspace({
  title,
  steps,
  rawMermaidCode,
  badgeLabel,
  subtitle,
  compact,
  isFullscreen,
  direction,
  onDirectionChange,
  onOpenFullscreen,
  onCloseFullscreen,
}: FlowchartWorkspaceProps): JSX.Element {
  const reactId = useId()
  const safeIdPrefix = useMemo(
    () => reactId.replace(/[^a-zA-Z0-9_-]/g, '') || 'flow',
    [reactId],
  )
  const renderSeqRef = useRef(0)
  const svgHostRef = useRef<HTMLElement | null>(null)

  const [renderResult, setRenderResult] = useState<{
    code: string
    svg: string
    error: string | null
  }>({ code: '', svg: '', error: null })
  const [copied, setCopied] = useState(false)

  const mermaidCode = useMemo(
    () => buildMermaidFlowchart(steps, direction, rawMermaidCode),
    [steps, direction, rawMermaidCode],
  )

  const isRendering = renderResult.code !== mermaidCode
  const renderError =
    renderResult.code === mermaidCode ? renderResult.error : null
  const svgMarkup = renderError ? '' : renderResult.svg

  const branchCount = useMemo(
    () =>
      steps.filter(
        (s) =>
          Boolean(s.decisionLabel || s.exceptionAction) ||
          s.stepType === 'decision' ||
          s.stepType === 'approval',
      ).length,
    [steps],
  )

  useEffect(() => {
    let cancelled = false
    renderSeqRef.current += 1
    const renderId = `ar-${safeIdPrefix}-${renderSeqRef.current}`

    void (async () => {
      // mermaid 不传容器时会把自己的临时渲染节点直接挂到 document.body 上参与正常流，
      // 多张流程图异步渲染期间会把文档撑高、引出根滚动条，导致百分比宽度布局整体重排。
      // 这里传一个沙箱容器承接渲染：fixed 定位脱离文档流（不撑高文档），
      // visibility:hidden 保留布局盒（mermaid 依赖 getBBox() 量文字，display:none 会量不到）。
      const sandbox = document.createElement('div')
      sandbox.setAttribute('aria-hidden', 'true')
      sandbox.style.position = 'fixed'
      sandbox.style.top = '0'
      sandbox.style.left = '0'
      sandbox.style.width = '1200px'
      sandbox.style.visibility = 'hidden'
      sandbox.style.pointerEvents = 'none'
      document.body.appendChild(sandbox)

      try {
        ensureMermaidInitialized()
        const { svg } = await mermaid.render(renderId, mermaidCode, sandbox)
        if (cancelled) return
        setRenderResult({ code: mermaidCode, svg, error: null })
      } catch (err) {
        const orphan =
          document.getElementById(renderId) ??
          document.getElementById(`d${renderId}`)
        orphan?.remove()
        if (cancelled) return
        setRenderResult({
          code: mermaidCode,
          svg: '',
          error:
            err instanceof Error
              ? `流程图渲染失败：${err.message}`
              : '流程图语法解析失败，已切换至结构化步骤视图。',
        })
      } finally {
        sandbox.remove()
      }
    })()

    return () => {
      cancelled = true
    }
  }, [mermaidCode, safeIdPrefix])

  useEffect(() => {
    const host = svgHostRef.current
    if (!host) return
    if (!svgMarkup) {
      host.innerHTML = ''
      return
    }
    host.innerHTML = svgMarkup
    const svgEl = host.querySelector('svg')
    if (svgEl) {
      svgEl.style.display = 'block'
      svgEl.style.maxWidth = 'none'
      svgEl.style.height = 'auto'
      svgEl.style.margin = '0 auto'
    }
  }, [svgMarkup])

  const handleCopyMermaid = async () => {
    try {
      await navigator.clipboard.writeText(mermaidCode)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  const handleExportSvg = () => {
    if (!svgMarkup) return
    const blob = new Blob([svgMarkup], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    const safeTitle = title
      .replace(/[\\/:*?"<>|\s]+/g, '-')
      .replace(/^-+|-+$/g, '')
    anchor.download = `${safeTitle || 'flowchart'}.svg`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return (
    <Card padding={3} variant="muted" xstyle={styles.canvasCard}>
      <VStack gap={compact && !isFullscreen ? 2 : 3}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <VStack gap={0}>
            <HStack gap={1} vAlign="center" wrap="wrap">
              <Text type="body" weight="semibold">
                {title}
              </Text>
              {badgeLabel && <Token size="sm" label={badgeLabel} />}
            </HStack>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Text type="supporting" hasTabularNumbers>
                {steps.length} 个节点
                {branchCount > 0 ? ` · ${branchCount} 处判断/异常分支` : ''}
              </Text>
              {subtitle && <Text type="supporting">{subtitle}</Text>}
            </HStack>
          </VStack>

          <HStack gap={1} vAlign="center" wrap="nowrap">
            {!rawMermaidCode && (
              <IconButton
                label={
                  direction === 'LR'
                    ? '当前横向 (LR)，点击切换为纵向 (TD)'
                    : '当前纵向 (TD)，点击切换为横向 (LR)'
                }
                size="sm"
                variant="ghost"
                tooltip={
                  direction === 'LR'
                    ? '当前横向 (LR)，点击切换为纵向 (TD)'
                    : '当前纵向 (TD)，点击切换为横向 (LR)'
                }
                icon={
                  <Icon
                    icon={
                      direction === 'LR'
                        ? ArrowsRightLeftIcon
                        : ArrowsUpDownIcon
                    }
                    size="sm"
                  />
                }
                onClick={() =>
                  onDirectionChange(direction === 'LR' ? 'TD' : 'LR')
                }
              />
            )}
            <IconButton
              label={copied ? '已复制 Mermaid 源码' : '复制 Mermaid 源码'}
              size="sm"
              variant="ghost"
              tooltip={copied ? '已复制 Mermaid 源码' : '复制 Mermaid 源码'}
              icon={
                <Icon
                  icon={copied ? CheckIcon : ClipboardDocumentIcon}
                  size="sm"
                />
              }
              onClick={() => void handleCopyMermaid()}
            />
            <IconButton
              label="导出 SVG 矢量图"
              size="sm"
              variant="ghost"
              tooltip="导出 SVG 矢量图"
              icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
              isDisabled={!svgMarkup}
              onClick={handleExportSvg}
            />
            {!isFullscreen && onOpenFullscreen && (
              <IconButton
                label="全屏查看流程图"
                size="sm"
                variant="ghost"
                tooltip="全屏查看流程图"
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

        <HStack gap={3} vAlign="center" wrap="wrap" xstyle={styles.hintStrip}>
          <HStack gap={1} vAlign="center" wrap="nowrap">
            <StackItem
              size="static"
              xstyle={[styles.legendSwatch, styles.swatchStart]}
            />
            <Text type="supporting">起止节点</Text>
          </HStack>
          <HStack gap={1} vAlign="center" wrap="nowrap">
            <StackItem
              size="static"
              xstyle={[styles.legendSwatch, styles.swatchNormal]}
            />
            <Text type="supporting">正常主流程</Text>
          </HStack>
          <HStack gap={1} vAlign="center" wrap="nowrap">
            <StackItem
              size="static"
              xstyle={[styles.legendSwatch, styles.swatchDecision]}
            />
            <Text type="supporting">条件判断</Text>
          </HStack>
          <HStack gap={1} vAlign="center" wrap="nowrap">
            <StackItem
              size="static"
              xstyle={[styles.legendSwatch, styles.swatchException]}
            />
            <Text type="supporting">异常 / 退回分支</Text>
          </HStack>
        </HStack>

        {renderError ? (
          <VStack gap={2}>
            <Banner
              status="warning"
              title="流程图渲染降级提示"
              description={renderError}
            />
            <HStack gap={2} wrap="wrap" vAlign="center">
              {steps.map((step, index) => (
                <StackItem
                  // biome-ignore lint/suspicious/noArrayIndexKey: 只读降级卡片无重排无内部状态，label 可能重复，下标参与 key 保证唯一
                  key={`${index}-${step.label}`}
                  size="static"
                  xstyle={styles.fallbackStepCard}
                >
                  <VStack gap={0}>
                    <Text type="body" weight="medium">
                      {index + 1}. {step.label}
                    </Text>
                    {(step.decisionLabel || step.exceptionAction) && (
                      <Text type="supporting">
                        {step.decisionLabel ? `${step.decisionLabel} ` : ''}
                        {step.exceptionAction
                          ? `异常：${step.exceptionAction}`
                          : ''}
                      </Text>
                    )}
                  </VStack>
                </StackItem>
              ))}
            </HStack>
          </VStack>
        ) : (
          <StackItem
            xstyle={[
              styles.svgStage,
              isFullscreen
                ? styles.svgStageFullscreen
                : compact
                  ? styles.svgStageCompact
                  : styles.svgStageRegular,
            ]}
          >
            {isRendering && !svgMarkup ? (
              <HStack hAlign="center" vAlign="center" gap={2} padding={4}>
                <Spinner size="sm" />
                <Text type="supporting">正在绘制标准流程图…</Text>
              </HStack>
            ) : null}
            <StackItem ref={svgHostRef} />
          </StackItem>
        )}
      </VStack>
    </Card>
  )
}

export function FlowchartCanvas({
  title,
  steps,
  mermaidCode,
  badgeLabel,
  subtitle,
  compact = false,
  defaultDirection = 'LR',
}: FlowchartCanvasProps): JSX.Element {
  const [direction, setDirection] = useState<'LR' | 'TD'>(defaultDirection)
  const [fullscreenOpen, setFullscreenOpen] = useState(false)

  return (
    <VStack gap={0}>
      {fullscreenOpen ? (
        <Card padding={3} variant="muted" xstyle={styles.canvasCard}>
          <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
            <Text type="supporting">已在全屏窗口中查看「{title}」流程图</Text>
            <Button
              label="返回内嵌视图"
              size="sm"
              variant="secondary"
              icon={<Icon icon={ArrowsPointingInIcon} size="sm" />}
              onClick={() => setFullscreenOpen(false)}
            />
          </HStack>
        </Card>
      ) : (
        <FlowchartWorkspace
          title={title}
          steps={steps}
          rawMermaidCode={mermaidCode}
          badgeLabel={badgeLabel}
          subtitle={subtitle}
          compact={compact}
          isFullscreen={false}
          direction={direction}
          onDirectionChange={setDirection}
          onOpenFullscreen={() => setFullscreenOpen(true)}
        />
      )}

      <Dialog
        isOpen={fullscreenOpen}
        onOpenChange={setFullscreenOpen}
        purpose="info"
        padding={4}
        width="94vw"
        maxHeight="90dvh"
      >
        <VStack gap={3}>
          <DialogHeader
            title={title}
            subtitle={
              subtitle ||
              '支持横向 / 纵向布局切换、复制 Mermaid 源码与导出 SVG 矢量图'
            }
            onOpenChange={setFullscreenOpen}
          />
          {fullscreenOpen && (
            <FlowchartWorkspace
              title={title}
              steps={steps}
              rawMermaidCode={mermaidCode}
              badgeLabel={badgeLabel}
              subtitle={subtitle}
              compact={compact}
              isFullscreen
              direction={direction}
              onDirectionChange={setDirection}
              onCloseFullscreen={() => setFullscreenOpen(false)}
            />
          )}
        </VStack>
      </Dialog>
    </VStack>
  )
}
