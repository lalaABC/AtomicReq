import { colorVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

const TITANIUM_GRADIENT =
  'linear-gradient(145deg, #454549 0%, #3d3d41 15%, #363839 30%, #3a3a3e 50%, #424246 70%, #3b3b3f 85%, #343438 100%)'

const BUTTON_GRADIENT =
  'linear-gradient(180deg, #424246 0%, #3a3a3e 30%, #363839 50%, #3a3a3e 70%, #424246 100%)'

export const iPhoneStyles = stylex.create({
  shellSingle: {
    position: 'relative',
    flex: '0 0 auto',
    height: 'min(760px, 100%)',
    maxHeight: '100%',
    aspectRatio: '71.5 / 149.6',
    maxWidth: '100%',
    alignSelf: 'center',
    overflow: 'visible',
  },
  shellGrid: {
    position: 'relative',
    flexShrink: 0,
    alignSelf: 'center',
    overflow: 'visible',
  },
  titaniumFrame: {
    position: 'relative',
    width: '100%',
    height: '100%',
    backgroundImage: TITANIUM_GRADIENT,
    padding: '3px',
    boxSizing: 'border-box',
    boxShadow:
      '0 25px 50px -12px rgba(0, 0, 0, 0.25), 0 12px 24px -8px rgba(0, 0, 0, 0.15)',
  },
  titaniumFrameSingle: {
    borderRadius: '52px',
  },
  titaniumFrameGrid: {
    borderRadius: '34px',
    boxShadow:
      '0 14px 28px -10px rgba(0, 0, 0, 0.22), 0 6px 12px -6px rgba(0, 0, 0, 0.12)',
  },
  titaniumFrameAnnotate: {
    boxShadow: `0 0 0 2px ${colorVars['--color-accent']}, 0 25px 50px -12px rgba(0, 0, 0, 0.25)`,
  },
  innerBezel: {
    position: 'relative',
    width: '100%',
    height: '100%',
    backgroundColor: '#0a0a0a',
    padding: '3px',
    boxSizing: 'border-box',
    overflow: 'hidden',
    isolation: 'isolate',
    transform: 'translateZ(0)',
  },
  innerBezelSingle: {
    borderRadius: '49px',
  },
  innerBezelGrid: {
    borderRadius: '31px',
  },
  screen: {
    position: 'relative',
    width: '100%',
    height: '100%',
    backgroundColor: colorVars['--color-background-card'],
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  screenSingle: {
    borderRadius: '46px',
  },
  screenGrid: {
    borderRadius: '28px',
  },
  frameHighlight: {
    position: 'absolute',
    inset: 0,
    pointerEvents: 'none',
    backgroundImage:
      'linear-gradient(135deg, rgba(255, 255, 255, 0.16) 0%, transparent 25%, transparent 75%, rgba(0, 0, 0, 0.12) 100%)',
  },
  frameHighlightSingle: {
    borderRadius: '52px',
  },
  frameHighlightGrid: {
    borderRadius: '34px',
  },
  leftButton: {
    position: 'absolute',
    left: '-3px',
    width: '3px',
    borderTopLeftRadius: '2px',
    borderBottomLeftRadius: '2px',
    backgroundImage: BUTTON_GRADIENT,
    pointerEvents: 'none',
    boxShadow:
      '-1px 0 0 0 rgba(255, 255, 255, 0.16), -2px 3px 5px -1px rgba(0, 0, 0, 0.34), inset 1px 0 1px rgba(255, 255, 255, 0.12)',
  },
  rightButton: {
    position: 'absolute',
    right: '-3px',
    width: '3px',
    borderTopRightRadius: '2px',
    borderBottomRightRadius: '2px',
    backgroundImage: BUTTON_GRADIENT,
    pointerEvents: 'none',
    boxShadow:
      '1px 0 0 0 rgba(255, 255, 255, 0.15), 2px 1px 3px -1px rgba(0, 0, 0, 0.25), inset -1px 0 1px rgba(255, 255, 255, 0.1)',
  },
  btnAction: {
    top: '20%',
    height: '22px',
  },
  btnVolUp: {
    top: '27%',
    height: '40px',
  },
  btnVolDown: {
    top: '36%',
    height: '40px',
  },
  btnPower: {
    top: '28%',
    height: '65px',
  },
  btnActionGrid: {
    top: '20%',
    height: '14px',
  },
  btnVolUpGrid: {
    top: '27%',
    height: '26px',
  },
  btnVolDownGrid: {
    top: '36%',
    height: '26px',
  },
  btnPowerGrid: {
    top: '28%',
    height: '42px',
  },
})
