import { VStack } from '@astryxdesign/core'
import type { ReactNode } from 'react'
import { iPhoneStyles } from './iPhoneFrameStyles'

type IPhoneFrameProps = {
  size?: 'single' | 'grid'
  width?: number
  height?: number
  isAnnotated?: boolean
  children: ReactNode
}

/**
 * 仿 iPhone 17 Pro 钛金属机身外框（参考 Cult UI apple-iphone-17-pro 分层思路）：
 * 钛金属外框 -> 极窄黑边 -> 圆角屏幕 -> 高光反射层 -> 四颗侧边物理按键。
 * 状态栏、灵动岛与底部 Home 条由内层 mobile-shell.html 统一渲染，避免双层重影。
 */
export function IPhoneFrame({
  size = 'single',
  width,
  height,
  isAnnotated = false,
  children,
}: IPhoneFrameProps) {
  const isGrid = size === 'grid'
  const gridDimensions =
    isGrid && width && height
      ? { width: `${width + 12}px`, height: `${height + 12}px` }
      : undefined

  return (
    <VStack
      gap={0}
      style={gridDimensions}
      xstyle={isGrid ? iPhoneStyles.shellGrid : iPhoneStyles.shellSingle}
    >
      <VStack
        gap={0}
        xstyle={[
          iPhoneStyles.titaniumFrame,
          isGrid
            ? iPhoneStyles.titaniumFrameGrid
            : iPhoneStyles.titaniumFrameSingle,
          isAnnotated && iPhoneStyles.titaniumFrameAnnotate,
        ]}
      >
        <VStack
          gap={0}
          xstyle={[
            iPhoneStyles.innerBezel,
            isGrid
              ? iPhoneStyles.innerBezelGrid
              : iPhoneStyles.innerBezelSingle,
          ]}
        >
          <VStack
            gap={0}
            xstyle={[
              iPhoneStyles.screen,
              isGrid ? iPhoneStyles.screenGrid : iPhoneStyles.screenSingle,
            ]}
          >
            {children}
          </VStack>
        </VStack>

        <VStack
          gap={0}
          aria-hidden="true"
          xstyle={[
            iPhoneStyles.frameHighlight,
            isGrid
              ? iPhoneStyles.frameHighlightGrid
              : iPhoneStyles.frameHighlightSingle,
          ]}
        />

        {/* 左侧操作键与音量键 */}
        <VStack
          gap={0}
          aria-hidden="true"
          xstyle={[
            iPhoneStyles.leftButton,
            isGrid ? iPhoneStyles.btnActionGrid : iPhoneStyles.btnAction,
          ]}
        />
        <VStack
          gap={0}
          aria-hidden="true"
          xstyle={[
            iPhoneStyles.leftButton,
            isGrid ? iPhoneStyles.btnVolUpGrid : iPhoneStyles.btnVolUp,
          ]}
        />
        <VStack
          gap={0}
          aria-hidden="true"
          xstyle={[
            iPhoneStyles.leftButton,
            isGrid ? iPhoneStyles.btnVolDownGrid : iPhoneStyles.btnVolDown,
          ]}
        />

        {/* 右侧电源键 */}
        <VStack
          gap={0}
          aria-hidden="true"
          xstyle={[
            iPhoneStyles.rightButton,
            isGrid ? iPhoneStyles.btnPowerGrid : iPhoneStyles.btnPower,
          ]}
        />
      </VStack>
    </VStack>
  )
}
