#!/usr/bin/env node
/**
 * AtomicReq UI Design-System Guard (AST-based)
 *
 * Enforces:
 * 1. Typography hierarchy (atomicreqcn theme):
 *    - typo/no-h1-in-page: disallow <Heading level={1}>
 *    - typo/no-large-text-as-heading: disallow <Text type="large">
 *    - typo/explicit-text-type: require explicit `type` prop on <Text>
 *    - typo/no-legacy-text-type: disallow <Text type="email|password">
 * 2. Spacing whitelist:
 *    - space/card-padding-whitelist: <Card padding> must be in {0, 3, 4}
 *    - space/gap-whitelist: <Grid|Stack|Inline|Flex gap> must be in {0, 1, 2, 3, 4}
 * 3. Layout anti-truncation & nesting guards:
 *    - layout/no-percent-min-textinput-in-hstack: disallow width="min(..., 100%)" on <TextInput> inside <HStack>
 *    - layout/table-action-column-min-width: enforce minimum pixel(N) width on table action columns by button count
 *    - layout/badge-shrink-guard: disallow dynamic <Text>/<Button> directly beside <Badge> in nowrap <HStack>
 *    - typo/no-nested-panel-h2: disallow <Heading level={2}> inside embedded *Panel.tsx components
 * 4. Astryx & Domain redlines:
 *    - redline/no-raw-html-box: disallow raw <div> and <span>
 *    - redline/togglebutton-callback: <ToggleButton> must use onPressedChange/pressedChangeAction, never onChange
 *    - redline/no-hardcoded-color: disallow hardcoded #hex colors in inline styles
 *    - redline/no-emoji: disallow Emoji characters in UI strings/JSX text
 *    - redline/glossary-forbidden: disallow forbidden domain terms from GLOSSARY.md
 *
 * Usage:
 *   node scripts/ui-guard.mjs          # check all files, exit 1 on violation
 *   node scripts/ui-guard.mjs --fix    # auto-fix deterministic violations, then re-check
 *   node scripts/ui-guard.mjs <file>   # check specific file(s)
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse } from '@babel/parser'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const WEB_ROOT = path.resolve(__dirname, '..')
const SCAN_TARGETS = [
  path.join(WEB_ROOT, 'src', 'pages'),
  path.join(WEB_ROOT, 'src', 'shell'),
  path.join(WEB_ROOT, 'src', 'App.tsx'),
]

const CARD_PADDING_WHITELIST = new Set([0, 3, 4])
const GAP_WHITELIST = new Set([0, 1, 2, 3, 4])
const GAP_COMPONENTS = new Set([
  'Grid',
  'Stack',
  'VStack',
  'HStack',
  'Inline',
  'Flex',
])
const LEGACY_TEXT_TYPES = new Set(['email', 'password'])
const FORBIDDEN_TERMS = [
  '报价单',
  '人民币',
  '单价元',
  '总价元',
  '施工团队',
  '原子族',
  '组合模板',
  '移交设计',
  '开发任务清单',
]

// Matches standard Emoji presentation characters (excludes basic symbols/punctuation/CJK)
const EMOJI_RE = /\p{Extended_Pictographic}/u
const HEX_COLOR_RE =
  /#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b/

function collectFiles(targets) {
  const files = []
  for (const target of targets) {
    if (!fs.existsSync(target)) continue
    const stat = fs.statSync(target)
    if (stat.isFile()) {
      if (target.endsWith('.tsx')) files.push(target)
      continue
    }
    const entries = fs.readdirSync(target, { withFileTypes: true })
    for (const entry of entries) {
      const full = path.join(target, entry.name)
      if (entry.isDirectory()) {
        files.push(...collectFiles([full]))
      } else if (entry.isFile() && entry.name.endsWith('.tsx')) {
        files.push(full)
      }
    }
  }
  return files.sort()
}

function getJsxName(nameNode) {
  if (!nameNode) return ''
  if (nameNode.type === 'JSXIdentifier') return nameNode.name
  if (nameNode.type === 'JSXMemberExpression') {
    return `${getJsxName(nameNode.object)}.${getJsxName(nameNode.property)}`
  }
  return ''
}

function getNumericAttrValue(attr) {
  if (!attr?.value) return null
  if (attr.value.type === 'JSXExpressionContainer') {
    const expr = attr.value.expression
    if (expr.type === 'NumericLiteral') return expr.value
  }
  if (attr.value.type === 'StringLiteral') {
    const n = Number(attr.value.value)
    if (!Number.isNaN(n)) return n
  }
  return null
}

function getStringAttrValue(attr) {
  if (!attr?.value) return null
  if (attr.value.type === 'StringLiteral') return attr.value.value
  if (
    attr.value.type === 'JSXExpressionContainer' &&
    attr.value.expression.type === 'StringLiteral'
  ) {
    return attr.value.expression.value
  }
  return null
}

function hasIgnoreComment(lines, lineNumber, ruleId) {
  const candidates = [lines[lineNumber - 1] ?? '', lines[lineNumber - 2] ?? '']
  for (const line of candidates) {
    const match = line.match(/ui-guard-ignore(?:\s+([a-z0-9/,-]+))?/i)
    if (!match) continue
    if (!match[1]) return true
    const allowed = match[1].split(',').map((s) => s.trim())
    if (allowed.includes(ruleId)) return true
  }
  return false
}

function walkAst(node, visitor, parent = null) {
  if (!node || typeof node !== 'object') return
  visitor(node, parent)
  for (const key of Object.keys(node)) {
    if (key === 'loc' || key === 'start' || key === 'end' || key === 'extra')
      continue
    const val = node[key]
    if (Array.isArray(val)) {
      for (const item of val) {
        if (item && typeof item.type === 'string') {
          walkAst(item, visitor, node)
        }
      }
    } else if (val && typeof val.type === 'string') {
      walkAst(val, visitor, node)
    }
  }
}

function analyzeFile(filePath) {
  const source = fs.readFileSync(filePath, 'utf8')
  const lines = source.split('\n')
  const ast = parse(source, {
    sourceType: 'module',
    plugins: ['typescript', 'jsx'],
  })

  const violations = []
  const fixes = []

  const report = (ruleId, node, message, fix = null) => {
    const line = node.loc?.start?.line ?? 1
    const col = (node.loc?.start?.column ?? 0) + 1
    if (hasIgnoreComment(lines, line, ruleId)) return
    violations.push({
      file: path.relative(WEB_ROOT, filePath),
      line,
      col,
      ruleId,
      message,
      fixable: Boolean(fix),
    })
    if (fix) fixes.push(fix)
  }

  const isPanelFile = path.basename(filePath).endsWith('Panel.tsx')

  const getAttrMap = (openingEl) => {
    const attrs = new Map()
    for (const attr of openingEl.attributes ?? []) {
      if (attr.type === 'JSXAttribute' && attr.name?.type === 'JSXIdentifier') {
        attrs.set(attr.name.name, attr)
      }
    }
    return attrs
  }

  const hasFlexShrinkZero = (openingEl) => {
    const styleAttr = getAttrMap(openingEl).get('style')
    if (
      styleAttr?.value?.type === 'JSXExpressionContainer' &&
      styleAttr.value.expression.type === 'ObjectExpression'
    ) {
      for (const prop of styleAttr.value.expression.properties) {
        if (
          prop.type === 'ObjectProperty' &&
          prop.key?.name === 'flexShrink' &&
          prop.value?.type === 'NumericLiteral' &&
          prop.value.value === 0
        ) {
          return true
        }
      }
    }
    return false
  }

  walkAst(ast.program, (node, parent) => {
    // 0-pre. redline/togglebutton-callback on <ToggleButton>
    // 官方回调是 onPressedChange / pressedChangeAction。传 onChange 不会报类型错
    // （BaseProps 继承了 React 的 onChange），但它绑的是 DOM change 事件，点击永不触发——
    // 胶囊看起来能点、实际全废。2026-12-04 新建项目弹窗 33 个胶囊就是这样全点不动的。
    if (
      (node.type === 'JSXElement' &&
        getJsxName(node.openingElement.name) === 'ToggleButton') ||
      (node.type === 'JSXSelfClosingElement' &&
        getJsxName(node.name) === 'ToggleButton')
    ) {
      const opening = node.type === 'JSXElement' ? node.openingElement : node
      const tAttrs = getAttrMap(opening)
      // ToggleButtonGroup 成员用 value 表达选中态，回调由组接管，不适用本规则
      const isGroupMember = tAttrs.has('value')
      if (
        !isGroupMember &&
        tAttrs.has('onChange') &&
        !tAttrs.has('onPressedChange') &&
        !tAttrs.has('pressedChangeAction')
      ) {
        report(
          'redline/togglebutton-callback',
          opening,
          'ToggleButton 传了 onChange：官方回调是 onPressedChange（或 pressedChangeAction）；onChange 绑的是 DOM change 事件，点击永不触发，胶囊会点不动',
        )
      }
    }

    // 0. layout/table-action-column-min-width on TableColumn ObjectExpression
    if (node.type === 'ObjectExpression') {
      let isActionCol = false
      let pixelWidth = null
      let pixelWidthNode = null
      let renderCellNode = null

      for (const prop of node.properties) {
        if (prop.type !== 'ObjectProperty') continue
        const keyName = prop.key?.name || prop.key?.value
        if (
          (keyName === 'key' &&
            prop.value?.type === 'StringLiteral' &&
            (prop.value.value === 'actions' ||
              prop.value.value === 'action')) ||
          (keyName === 'header' &&
            prop.value?.type === 'StringLiteral' &&
            prop.value.value === '操作')
        ) {
          isActionCol = true
        }
        if (
          keyName === 'width' &&
          prop.value?.type === 'CallExpression' &&
          prop.value.callee?.name === 'pixel' &&
          prop.value.arguments?.[0]?.type === 'NumericLiteral'
        ) {
          pixelWidth = prop.value.arguments[0].value
          pixelWidthNode = prop.value
        }
        if (keyName === 'renderCell') {
          renderCellNode = prop.value
        }
      }

      if (isActionCol && pixelWidth !== null && renderCellNode) {
        let maxButtonsInRow = 0
        let hasIconButton = false
        walkAst(renderCellNode, (inner) => {
          if (
            inner.type === 'JSXElement' &&
            getJsxName(inner.openingElement.name) === 'HStack'
          ) {
            let count = 0
            walkAst(inner, (sub) => {
              if (
                sub.type === 'JSXOpeningElement' &&
                getJsxName(sub.name) === 'Button'
              ) {
                count += 1
                if (getAttrMap(sub).has('icon')) hasIconButton = true
              }
            })
            if (count > maxButtonsInRow) maxButtonsInRow = count
          } else if (
            inner.type === 'JSXOpeningElement' &&
            getJsxName(inner.name) === 'Button'
          ) {
            if (maxButtonsInRow === 0) maxButtonsInRow = 1
            if (getAttrMap(inner).has('icon')) hasIconButton = true
          }
        })
        const minRequired =
          maxButtonsInRow >= 3
            ? 220
            : maxButtonsInRow === 2
              ? 144
              : maxButtonsInRow === 1 && hasIconButton
                ? 96
                : 0
        if (minRequired > 0 && pixelWidth < minRequired) {
          report(
            'layout/table-action-column-min-width',
            pixelWidthNode,
            `表格操作列单行最多含 ${maxButtonsInRow} 个按钮，当前 width: pixel(${pixelWidth}) 小于安全底线 pixel(${minRequired})，易导致按钮文字截断`,
          )
        }
      }
    }

    // 0b. layout/no-percent-min-textinput-in-hstack & layout/badge-shrink-guard on <HStack>
    if (
      node.type === 'JSXElement' &&
      getJsxName(node.openingElement.name) === 'HStack'
    ) {
      const hAttrs = getAttrMap(node.openingElement)
      const isWrapped = getStringAttrValue(hAttrs.get('wrap')) === 'wrap'
      const directEls = node.children.filter((c) => c.type === 'JSXElement')

      let hasDirectBadge = false
      let badgeEl = null
      let hasDynamicTextOrBtn = false

      for (const child of directEls) {
        const cName = getJsxName(child.openingElement.name)
        const cAttrs = getAttrMap(child.openingElement)
        if (cName === 'TextInput') {
          const wVal = getStringAttrValue(cAttrs.get('width'))
          if (wVal && /min\([^)]*100%/.test(wVal)) {
            report(
              'layout/no-percent-min-textinput-in-hstack',
              cAttrs.get('width'),
              '<HStack> 内禁止对 <TextInput> 使用 width="min(..., 100%)"，会挤压同排按钮导致文字截断，请改用固定像素宽度（如 width={220}）',
            )
          }
        }
        if (cName === 'Badge' && !hasFlexShrinkZero(child.openingElement)) {
          hasDirectBadge = true
          badgeEl = child.openingElement
        }
        if (cName === 'Text') {
          const hasExpr = child.children.some(
            (ch) => ch.type === 'JSXExpressionContainer',
          )
          if (hasExpr) hasDynamicTextOrBtn = true
        }
        if (cName === 'Button') {
          const lbl = cAttrs.get('label')
          if (lbl?.value?.type === 'JSXExpressionContainer') {
            hasDynamicTextOrBtn = true
          }
        }
      }

      if (!isWrapped && hasDirectBadge && hasDynamicTextOrBtn && badgeEl) {
        report(
          'layout/badge-shrink-guard',
          badgeEl,
          '非换行 <HStack> 中 <Badge> 与动态文本/按钮并排，请给 <HStack> 加 wrap="wrap" 或给 <Badge> 外层加 <StackItem style={{ flexShrink: 0 }}> 防止徽标被挤扁',
        )
      }
    }

    if (node.type === 'JSXOpeningElement') {
      const name = getJsxName(node.name)
      const attrs = getAttrMap(node)

      // 1. redline/no-raw-html-box
      if (name === 'div' || name === 'span') {
        report(
          'redline/no-raw-html-box',
          node,
          `禁止使用原生 <${name}>，请改用 Astryx 布局/文本组件（Box/Stack/Inline/Grid/Text）`,
        )
      }

      // 2. typo/no-h1-in-page & typo/no-nested-panel-h2
      if (name === 'Heading') {
        const levelAttr = attrs.get('level')
        const level = getNumericAttrValue(levelAttr)
        if (level === 1) {
          report(
            'typo/no-h1-in-page',
            levelAttr,
            '页面标题统一使用 <Heading level={2}> (20px)，禁止使用 level={1}',
            {
              start: levelAttr.value.start,
              end: levelAttr.value.end,
              replacement: '{2}',
            },
          )
        } else if (level === 2 && isPanelFile) {
          report(
            'typo/no-nested-panel-h2',
            levelAttr,
            '嵌入式子面板 (*Panel.tsx) 禁止使用 <Heading level={2}>（避免与外层页面主标题双层堆叠），请改用 level={3}',
            {
              start: levelAttr.value.start,
              end: levelAttr.value.end,
              replacement: '{3}',
            },
          )
        }
      }

      // 3. Text typography rules
      if (name === 'Text') {
        const typeAttr = attrs.get('type')
        if (!typeAttr) {
          report(
            'typo/explicit-text-type',
            node,
            '<Text> 必须显式声明 type 属性（如 type="body" 或 type="supporting"），防止字号隐式漂移',
            {
              start: node.name.end,
              end: node.name.end,
              replacement: ' type="body"',
            },
          )
        } else {
          const typeVal = getStringAttrValue(typeAttr)
          if (typeVal === 'large') {
            report(
              'typo/no-large-text-as-heading',
              typeAttr,
              '禁止使用 <Text type="large">，页面/区块标题请改用 <Heading level={2|3}>，强调正文请用 <Text type="body" weight="semibold">',
            )
          } else if (typeVal && LEGACY_TEXT_TYPES.has(typeVal)) {
            report(
              'typo/no-legacy-text-type',
              typeAttr,
              `禁止使用 <Text type="${typeVal}">，请统一使用 type="body"`,
              {
                start: typeAttr.value.start,
                end: typeAttr.value.end,
                replacement: '"body"',
              },
            )
          }
        }
      }

      // 4. space/card-padding-whitelist
      if (name === 'Card') {
        const padAttr = attrs.get('padding')
        const padVal = getNumericAttrValue(padAttr)
        if (padVal !== null && !CARD_PADDING_WHITELIST.has(padVal)) {
          const target = padVal <= 2 ? 3 : 4
          report(
            'space/card-padding-whitelist',
            padAttr,
            `<Card padding={${padVal}}> 不在白名单 {0, 3, 4} 中，建议改为 padding={${target}}`,
            {
              start: padAttr.value.start,
              end: padAttr.value.end,
              replacement: `{${target}}`,
            },
          )
        }
      }

      // 4b. space/dialog-padding-required
      if (name === 'Dialog') {
        const padAttr = attrs.get('padding')
        const padVal = getNumericAttrValue(padAttr)
        if (padVal === 0) {
          report(
            'space/dialog-padding-required',
            padAttr,
            '禁止给 <Dialog> 设置 padding={0}（会导致 DialogHeader 标题贴边），请使用 padding={4} 或省略使用默认内边距',
            {
              start: padAttr.value.start,
              end: padAttr.value.end,
              replacement: '{4}',
            },
          )
        }
      }

      // 5. space/gap-whitelist
      if (GAP_COMPONENTS.has(name)) {
        const gapAttr = attrs.get('gap')
        const gapVal = getNumericAttrValue(gapAttr)
        if (gapVal !== null && !GAP_WHITELIST.has(gapVal)) {
          report(
            'space/gap-whitelist',
            gapAttr,
            `<${name} gap={${gapVal}}> 不在白名单 {0, 1, 2, 3, 4} 中，建议改为 gap={4}`,
            {
              start: gapAttr.value.start,
              end: gapAttr.value.end,
              replacement: '{4}',
            },
          )
        }
      }

      // 6. redline/no-hardcoded-color in inline style={{ ... }}
      const styleAttr = attrs.get('style')
      if (
        styleAttr?.value?.type === 'JSXExpressionContainer' &&
        styleAttr.value.expression.type === 'ObjectExpression'
      ) {
        for (const prop of styleAttr.value.expression.properties) {
          if (
            prop.type === 'ObjectProperty' &&
            prop.value.type === 'StringLiteral' &&
            HEX_COLOR_RE.test(prop.value.value)
          ) {
            report(
              'redline/no-hardcoded-color',
              prop.value,
              `内联样式禁止硬编码色值 "${prop.value.value}"，请改用主题 token (var(--color-*))`,
            )
          }
        }
      }
    }

    // 6b. stylex.create(...) 防偷懒守卫：禁止硬编码 #hex 与手写 display: 'grid'
    if (
      node.type === 'CallExpression' &&
      node.callee?.type === 'MemberExpression' &&
      node.callee.object?.type === 'Identifier' &&
      node.callee.object.name === 'stylex' &&
      node.callee.property?.type === 'Identifier' &&
      node.callee.property.name === 'create' &&
      node.arguments[0]?.type === 'ObjectExpression'
    ) {
      walkAst(node.arguments[0], (inner) => {
        if (inner.type !== 'ObjectProperty') return
        const keyName =
          inner.key.type === 'Identifier'
            ? inner.key.name
            : inner.key.type === 'StringLiteral'
              ? inner.key.value
              : ''
        if (inner.value.type === 'StringLiteral') {
          if (HEX_COLOR_RE.test(inner.value.value)) {
            report(
              'redline/no-stylex-hardcoded-color',
              inner.value,
              `stylex.create 禁止硬编码色值 "${inner.value.value}"，请改用 colorVars 主题 token`,
            )
          }
          if (keyName === 'display' && inner.value.value === 'grid') {
            report(
              'redline/no-handrolled-css-grid',
              inner.value,
              '禁止在 stylex.create 手写 display: "grid"，请改用官方 @astryxdesign/core/Grid 组件',
            )
          }
        }
      })
    }

    // 7. redline/no-emoji & redline/glossary-forbidden on JSXText & StringLiteral
    if (node.type === 'JSXText' || node.type === 'StringLiteral') {
      // Skip import/export paths and object keys
      if (
        parent?.type === 'ImportDeclaration' ||
        parent?.type === 'ExportNamedDeclaration' ||
        parent?.type === 'ExportAllDeclaration'
      ) {
        return
      }
      const text = node.value
      if (typeof text !== 'string' || !text.trim()) return

      if (EMOJI_RE.test(text)) {
        report(
          'redline/no-emoji',
          node,
          `UI 文案禁止包含 Emoji 字符: "${text.trim().slice(0, 40)}"`,
        )
      }

      for (const term of FORBIDDEN_TERMS) {
        if (text.includes(term)) {
          report(
            'redline/glossary-forbidden',
            node,
            `命中 GLOSSARY.md 禁用业务词「${term}」`,
          )
        }
      }
    }
  })

  return { source, violations, fixes }
}

function applyFixes(filePath, source, fixes) {
  if (fixes.length === 0) return false
  // Deduplicate and sort descending by start offset
  const sorted = [...fixes].sort((a, b) => b.start - a.start)
  let next = source
  let lastStart = Infinity
  let applied = 0
  for (const fix of sorted) {
    if (fix.end > lastStart) continue // skip overlapping
    next = next.slice(0, fix.start) + fix.replacement + next.slice(fix.end)
    lastStart = fix.start
    applied += 1
  }
  if (applied > 0 && next !== source) {
    fs.writeFileSync(filePath, next, 'utf8')
    return true
  }
  return false
}

function main() {
  const args = process.argv.slice(2)
  const fixMode = args.includes('--fix')
  const explicitPaths = args
    .filter((a) => !a.startsWith('--'))
    .map((p) => path.resolve(process.cwd(), p))

  const targets = explicitPaths.length > 0 ? explicitPaths : SCAN_TARGETS
  const files = collectFiles(targets)

  let fixedFileCount = 0
  if (fixMode) {
    for (const file of files) {
      const { source, fixes } = analyzeFile(file)
      if (applyFixes(file, source, fixes)) {
        fixedFileCount += 1
      }
    }
  }

  const allViolations = []
  for (const file of files) {
    const { violations } = analyzeFile(file)
    allViolations.push(...violations)
  }

  if (fixMode && fixedFileCount > 0) {
    console.log(
      `[ui-guard] 自动修复了 ${fixedFileCount} 个文件中的确定性违规。`,
    )
  }

  if (allViolations.length === 0) {
    console.log(
      `[ui-guard] PASS — 已检查 ${files.length} 个 TSX 文件，0 违规。`,
    )
    process.exit(0)
  }

  const byRule = new Map()
  for (const v of allViolations) {
    byRule.set(v.ruleId, (byRule.get(v.ruleId) ?? 0) + 1)
    const tag = v.fixable ? '[可 --fix]' : '[需人工]'
    console.error(
      `${v.file}:${v.line}:${v.col}  ${v.ruleId} ${tag}  ${v.message}`,
    )
  }

  console.error('\n[ui-guard] 违规汇总:')
  for (const [ruleId, count] of [...byRule.entries()].sort(
    (a, b) => b[1] - a[1],
  )) {
    console.error(`  - ${ruleId}: ${count}`)
  }
  console.error(
    `\n[ui-guard] FAIL — 共 ${allViolations.length} 处违规（已检查 ${files.length} 个文件）。`,
  )
  process.exit(1)
}

main()
