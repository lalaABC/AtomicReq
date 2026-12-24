import assert from 'node:assert/strict'
import test from 'node:test'
import { validateDocumentDraft } from '../src/validate-draft.js'

const payload = {
  audience: 'customer',
  sectionOutline: [
    { id: 'intro' },
    { id: 'overview' },
    { id: 'roles' },
    { id: 'scope' },
    { id: 'quality' },
    { id: 'interfaces' },
    { id: 'acceptance' },
    { id: 'tracking' },
    { id: 'excluded' },
    { id: 'appendix' },
  ],
  ids: { fr: ['FR-01-01'], ac: ['AC-01'], nfr: [], tbd: [] },
  requirements: [
    {
      code: 'FR-01-01',
      name: '修改密码',
      group: '账号',
      acceptance_ids: ['AC-01'],
      pending_id: null,
    },
  ],
  acceptance: [{ code: 'AC-01', feature: 'FR-01-01' }],
  prototype: { status: 'ready' },
  questions: [],
  pending: [],
  nonFunctional: [],
}

function draft(text = '支持账号密码登录和修改密码。') {
  return {
    title: '账号需求说明',
    subtitle: '说明登录和修改密码的业务范围',
    conflicts: [],
    sections: payload.sectionOutline.map((section) => {
      if (section.id === 'intro') {
        return {
          ...section,
          blocks: [
            { type: 'paragraph', text: '1.1 编写目的：说明账号安全。' },
            { type: 'paragraph', text: '1.2 本期范围与边界：登录与修改密码。' },
            {
              type: 'paragraph',
              text: '1.3 关键业务术语：原密码用于核对身份。',
            },
            { type: 'paragraph', text: '1.4 依据与参考资料：已确认需求。' },
          ],
        }
      }
      if (section.id === 'scope') {
        return {
          ...section,
          blocks: [
            {
              type: 'table',
              headers: ['编号', '名称', '需求描述', '业务规则', '异常与验收'],
              rows: [
                [
                  'FR-01-01',
                  '修改密码',
                  text,
                  '输入原密码和新密码并校验',
                  '原密码不正确时提示重新输入并保留账号可继续操作',
                ],
              ],
            },
            { type: 'heading', level: 3, text: '业务联动' },
            {
              type: 'bullets',
              items: [
                '修改成功后进入业务首页并继续办理。',
                '登录密码需满足复杂度要求。',
              ],
            },
            { type: 'heading', level: 3, text: '关键边界' },
            {
              type: 'bullets',
              items: ['未登录人员不能修改密码。', '新密码不能与原密码相同。'],
            },
            { type: 'heading', level: 3, text: '走查与待确认' },
            {
              type: 'bullets',
              items: [
                '核对忘记密码时是否展示明确入口。',
                '核对输入原密码后能否正常继续。',
              ],
            },
          ],
        }
      }
      return {
        ...section,
        blocks: [{ type: 'paragraph', text: '按已确认的业务范围办理。' }],
      }
    }),
  }
}

test('正常登录和改密业务表述通过客户版校验', () => {
  for (const text of [
    '支持账号密码登录和修改密码',
    '用户输入原密码和新密码，校验通过后更新密码',
    '登录密码需满足复杂度要求',
    '密码：需满足复杂度要求',
  ]) {
    assert.deepEqual(validateDocumentDraft(draft(text), payload), [])
  }
})

test('明确写出的凭据、内部编码和权限码按具体原因拦截且不回显秘密', () => {
  for (const [text, expected] of [
    ['示例密码：Abcdefg', '登录凭据'],
    ['Authorization: Bearer abcdefghijkl', '登录凭据'],
    ['Token=secretvalue', '登录凭据'],
    ['sk-1234567890123456', '登录凭据'],
    ['参考 ASM-38 办理', '内部编号或系统标识'],
    ['files:read', '权限码'],
    ['测试步骤见下', '内部研发用语或过程说明'],
    ['localhost', '内网地址'],
  ]) {
    const problems = validateDocumentDraft(draft(text), payload)
    assert(
      problems.some((problem) => problem.includes(expected)),
      text,
    )
    assert(!problems.join('').includes('abcdefghijkl'))
  }
})
