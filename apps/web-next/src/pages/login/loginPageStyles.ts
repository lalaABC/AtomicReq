import {
  colorVars,
  radiusVars,
  spacingVars,
} from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

const bgFlow = stylex.keyframes({
  '0%': { backgroundPosition: '0% 50%' },
  '50%': { backgroundPosition: '100% 50%' },
  '100%': { backgroundPosition: '0% 50%' },
})

const driftOne = stylex.keyframes({
  '0%': { transform: 'translate3d(-6vw, -4vh, 0) scale(1)' },
  '33%': { transform: 'translate3d(22vw, 14vh, 0) scale(1.18)' },
  '66%': { transform: 'translate3d(8vw, 30vh, 0) scale(0.95)' },
  '100%': { transform: 'translate3d(-6vw, -4vh, 0) scale(1)' },
})

const driftTwo = stylex.keyframes({
  '0%': { transform: 'translate3d(4vw, 6vh, 0) scale(1.08)' },
  '33%': { transform: 'translate3d(-24vw, -12vh, 0) scale(0.92)' },
  '66%': { transform: 'translate3d(-12vw, -28vh, 0) scale(1.16)' },
  '100%': { transform: 'translate3d(4vw, 6vh, 0) scale(1.08)' },
})

const driftThree = stylex.keyframes({
  '0%': { transform: 'translate3d(0, 0, 0) scale(0.96)' },
  '50%': { transform: 'translate3d(-26vw, -18vh, 0) scale(1.22)' },
  '100%': { transform: 'translate3d(0, 0, 0) scale(0.96)' },
})

export const loginStyles = stylex.create({
  page: {
    position: 'relative',
    minHeight: '100vh',
    width: '100%',
    overflow: 'hidden',
    backgroundImage:
      'linear-gradient(-45deg, #e0f2fe, #eff6ff, #ede9fe, #dbeafe)',
    backgroundSize: '300% 300%',
    animationName: bgFlow,
    animationDuration: '12s',
    animationTimingFunction: 'ease-in-out',
    animationIterationCount: 'infinite',
    padding: spacingVars['--spacing-5'],
    boxSizing: 'border-box',
  },
  bgLayer: {
    position: 'fixed',
    inset: 0,
    overflow: 'hidden',
    pointerEvents: 'none',
    zIndex: 0,
  },
  bgOrbBlue: {
    position: 'absolute',
    top: '-12%',
    left: '-6%',
    width: '48vw',
    height: '48vw',
    maxWidth: '720px',
    maxHeight: '720px',
    borderRadius: '50%',
    backgroundImage:
      'radial-gradient(circle, rgba(37, 99, 235, 0.45) 0%, rgba(59, 130, 246, 0.18) 42%, transparent 70%)',
    filter: 'blur(36px)',
    animationName: driftOne,
    animationDuration: '10s',
    animationTimingFunction: 'ease-in-out',
    animationIterationCount: 'infinite',
    willChange: 'transform',
  },
  bgOrbIndigo: {
    position: 'absolute',
    right: '-8%',
    bottom: '-14%',
    width: '52vw',
    height: '52vw',
    maxWidth: '760px',
    maxHeight: '760px',
    borderRadius: '50%',
    backgroundImage:
      'radial-gradient(circle, rgba(99, 102, 241, 0.42) 0%, rgba(139, 92, 246, 0.16) 45%, transparent 70%)',
    filter: 'blur(40px)',
    animationName: driftTwo,
    animationDuration: '12s',
    animationTimingFunction: 'ease-in-out',
    animationIterationCount: 'infinite',
    willChange: 'transform',
  },
  bgOrbCyan: {
    position: 'absolute',
    top: '32%',
    left: '48%',
    width: '36vw',
    height: '36vw',
    maxWidth: '560px',
    maxHeight: '560px',
    borderRadius: '50%',
    backgroundImage:
      'radial-gradient(circle, rgba(14, 165, 233, 0.38) 0%, rgba(56, 189, 248, 0.14) 44%, transparent 70%)',
    filter: 'blur(32px)',
    animationName: driftThree,
    animationDuration: '8s',
    animationTimingFunction: 'ease-in-out',
    animationIterationCount: 'infinite',
    willChange: 'transform',
  },
  bgDotGrid: {
    position: 'absolute',
    inset: 0,
    backgroundImage:
      'radial-gradient(rgba(15, 23, 42, 0.08) 1px, transparent 1px)',
    backgroundSize: '24px 24px',
    maskImage:
      'radial-gradient(ellipse at 50% 50%, rgba(0, 0, 0, 0.55) 0%, transparent 78%)',
  },
  cardWrap: {
    position: 'relative',
    zIndex: 1,
    width: '100%',
    maxWidth: '920px',
    marginInlineStart: 'auto',
    marginInlineEnd: 'auto',
  },
  splitCard: {
    overflow: 'hidden',
    borderRadius: radiusVars['--radius-container'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    backgroundColor: colorVars['--color-background-card'],
    boxShadow:
      '0 24px 48px -16px rgba(15, 23, 42, 0.12), 0 8px 18px -8px rgba(15, 23, 42, 0.06)',
  },
  splitGrid: {
    display: 'grid',
    gridTemplateColumns: {
      default: 'minmax(0, 1.02fr) minmax(0, 1fr)',
      '@media (max-width: 760px)': '1fr',
    },
    minHeight: {
      default: '540px',
      '@media (max-width: 760px)': 'auto',
    },
  },
  brandPane: {
    position: 'relative',
    padding: spacingVars['--spacing-6'],
    justifyContent: 'space-between',
    backgroundImage:
      'radial-gradient(circle at 20% 15%, rgba(59, 130, 246, 0.28) 0%, transparent 52%), linear-gradient(155deg, #0f172a 0%, #111827 52%, #1e293b 100%)',
    color: '#f8fafc',
    overflow: 'hidden',
    minHeight: {
      default: '540px',
      '@media (max-width: 760px)': '168px',
    },
  },
  brandGridOverlay: {
    position: 'absolute',
    inset: 0,
    pointerEvents: 'none',
    backgroundImage:
      'linear-gradient(to right, rgba(255, 255, 255, 0.04) 1px, transparent 1px), linear-gradient(to bottom, rgba(255, 255, 255, 0.04) 1px, transparent 1px)',
    backgroundSize: '40px 40px',
    maskImage:
      'radial-gradient(ellipse at 30% 30%, rgba(0, 0, 0, 0.85) 0%, transparent 72%)',
  },
  brandContent: {
    position: 'relative',
    zIndex: 1,
    flex: 1,
    justifyContent: 'space-between',
  },
  logoMark: {
    width: '36px',
    height: '36px',
    borderRadius: radiusVars['--radius-element'],
    backgroundImage: 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)',
    boxShadow: '0 6px 16px -4px rgba(37, 99, 235, 0.55)',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  brandTitle: {
    color: '#f8fafc',
  },
  brandSubtitle: {
    color: 'rgba(226, 232, 240, 0.78)',
  },
  brandHeadline: {
    color: '#f8fafc',
    maxWidth: '18ch',
    lineHeight: 1.35,
  },
  formPane: {
    paddingBlock: spacingVars['--spacing-6'],
    paddingInline: {
      default: spacingVars['--spacing-6'],
      '@media (max-width: 760px)': spacingVars['--spacing-5'],
    },
    justifyContent: 'center',
    backgroundColor: colorVars['--color-background-card'],
  },
  formInner: {
    width: '100%',
    maxWidth: '340px',
    marginInlineStart: 'auto',
    marginInlineEnd: 'auto',
  },
  fullWidth: {
    width: '100%',
  },
})
