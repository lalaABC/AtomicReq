import {
  colorVars,
  radiusVars,
  spacingVars,
} from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

// 切页进度条动画：550ms 内从 0 展开到 82%（配 setTimeout 收条）
const pageSwitchBarAnim = stylex.keyframes({
  from: { width: '0%' },
  to: { width: '82%' },
})

export const protoStyles = stylex.create({
  panelRoot: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    height: '100%',
    minHeight: 0,
    overflow: {
      default: 'hidden',
      '@media (max-width: 1080px)': 'auto',
    },
  },
  noShrink: {
    flexShrink: 0,
  },
  workbenchCard: {
    flex: {
      default: 1,
      '@media (max-width: 1080px)': '0 0 auto',
    },
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
    overflow: {
      default: 'hidden',
      '@media (max-width: 1080px)': 'visible',
    },
  },
  workbenchRow: {
    flex: 1,
    minHeight: 0,
    width: '100%',
    flexDirection: {
      default: 'row',
      '@media (max-width: 1080px)': 'column',
    },
    overflow: {
      default: 'hidden',
      '@media (max-width: 1080px)': 'visible',
    },
  },
  leftCol: {
    width: {
      default: '220px',
      '@media (max-width: 1080px)': '100%',
    },
    flexShrink: 0,
    height: {
      default: '100%',
      '@media (max-width: 1080px)': 'auto',
    },
    minHeight: 0,
    overflowY: {
      default: 'auto',
      '@media (max-width: 1080px)': 'visible',
    },
    borderInlineEndWidth: {
      default: '1px',
      '@media (max-width: 1080px)': '0px',
    },
    borderInlineEndStyle: 'solid',
    borderInlineEndColor: colorVars['--color-border'],
    borderBlockEndWidth: {
      default: '0px',
      '@media (max-width: 1080px)': '1px',
    },
    borderBlockEndStyle: 'solid',
    borderBlockEndColor: colorVars['--color-border'],
  },
  navRow: {
    borderRadius: radiusVars['--radius-element'],
    cursor: 'pointer',
    minHeight: '30px',
    backgroundColor: {
      default: 'transparent',
      ':hover': colorVars['--color-overlay-hover'],
    },
    transition: 'background-color 120ms ease',
  },
  navRowActive: {
    backgroundColor: {
      default: colorVars['--color-accent-muted'],
      ':hover': colorVars['--color-accent-muted'],
    },
    color: colorVars['--color-text-accent'],
  },
  navRowClickArea: {
    flex: 1,
    minWidth: 0,
    cursor: 'pointer',
    outline: 'none',
    ':focus-visible': {
      textDecorationLine: 'underline',
    },
  },
  summaryBox: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-element'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
  },
  centerStageCol: {
    flex: 1,
    minWidth: 0,
    minHeight: {
      default: 0,
      '@media (max-width: 1080px)': '540px',
    },
    height: {
      default: '100%',
      '@media (max-width: 1080px)': '540px',
    },
    backgroundColor: colorVars['--color-background-body'],
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
  },
  stageCanvasArea: {
    flex: 1,
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacingVars['--spacing-3'],
    overflow: 'hidden',
  },
  canvasFrameWrap: {
    position: 'relative',
    flex: 1,
    minHeight: 0,
    backgroundColor: colorVars['--color-background-card'],
    borderRadius: radiusVars['--radius-container'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  canvasFrameWrapDesktop: {
    width: '100%',
  },
  canvasFrameWrapMobile: {
    flex: '0 0 auto',
    height: 'min(760px, 100%)',
    maxHeight: '100%',
    aspectRatio: '390 / 796',
    maxWidth: '100%',
    alignSelf: 'center',
    backgroundColor: colorVars['--color-text-primary'],
    borderRadius: '34px',
    borderWidth: '8px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-text-primary'],
    boxShadow: '0 20px 48px rgba(15, 23, 42, 0.14)',
    isolation: 'isolate',
    transform: 'translateZ(0)',
  },
  canvasFrameWrapAnnotate: {
    borderColor: colorVars['--color-accent'],
    borderWidth: '2px',
  },
  canvasIframe: {
    flex: 1,
    width: '100%',
    height: '100%',
    minHeight: 0,
    borderWidth: 0,
    display: 'block',
  },
  canvasIframeMobile: {
    borderRadius: '26px',
    overflow: 'hidden',
    backgroundColor: colorVars['--color-background-card'],
  },
  demoSplitBody: {
    flex: 1,
    width: '100%',
    minHeight: 0,
    display: 'flex',
    flexDirection: {
      default: 'row',
      '@media (max-width: 1080px)': 'column',
    },
    overflow: 'hidden',
  },
  demoPhoneStage: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    height: '100%',
    padding: spacingVars['--spacing-4'],
    backgroundColor: colorVars['--color-background-body'],
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  // 切页时的顶部极细进度条（贴画布容器上缘）
  pageSwitchBar: {
    position: 'absolute',
    top: 0,
    left: 0,
    height: 2,
    width: '82%',
    backgroundColor: colorVars['--color-accent'],
    animationName: pageSwitchBarAnim,
    animationDuration: '550ms',
    animationTimingFunction: 'ease-out',
    animationFillMode: 'both',
    zIndex: 10,
  },
  presentRoot: {
    position: 'fixed',
    inset: 0,
    zIndex: 90,
    backgroundColor: colorVars['--color-background-body'],
    display: 'flex',
    flexDirection: 'column',
  },
  // 纯净演示的画布容器：iframe 铺满整个可用区域。
  // 原型产物的 AppShell 外壳（左侧页面导航 + 中栏舞台）就在 iframe 内部，
  // 必须拿到完整视口宽度，外壳的响应式断点才会展开导航；不能再套手机窄框。
  presentFrame: {
    flex: 1,
    minHeight: 0,
    width: '100%',
    backgroundColor: colorVars['--color-background-card'],
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  // 纯净演示的退出胶囊：右上角低调浮钮，绝不压住手机状态栏或顶栏
  presentExitPill: {
    position: 'absolute',
    top: spacingVars['--spacing-3'],
    right: spacingVars['--spacing-4'],
    zIndex: 100,
    borderRadius: radiusVars['--radius-full'],
  },
  emptyScrollArea: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    padding: spacingVars['--spacing-6'],
  },
  emptyCenterBox: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
    alignItems: 'center',
  },
  emptyCardLimit: {
    width: '100%',
    maxWidth: '42rem',
  },
  pageListScroll: {
    maxHeight: '14rem',
    overflowY: 'auto',
  },
  compactListRow: {
    borderRadius: radiusVars['--radius-element'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    backgroundColor: colorVars['--color-background-surface'],
  },
  drawerBody: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
  },
})
