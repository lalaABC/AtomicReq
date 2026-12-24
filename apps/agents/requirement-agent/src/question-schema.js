import { Type } from 'typebox'

export const questionsSchema = Type.Array(
  Type.Object({
    question: Type.String({ description: '完整大白话业务确认问题' }),
    why: Type.Optional(
      Type.String({
        description: '为什么要确认（如直接影响工时、架构或合规）',
      }),
    ),
    required: Type.Optional(
      Type.Boolean({ description: '是否关键必答问题，默认 true' }),
    ),
    kind: Type.Optional(
      Type.String({
        description:
          '问题形态：single（默认）/ multi / endpoints / tech_stack / confirm / number / text / fields / table',
      }),
    ),
    unit: Type.Optional(
      Type.String({ description: 'number 题的单位，如：单/天、人' }),
    ),
    columns: Type.Optional(
      Type.Array(Type.String(), {
        description: 'table 题的列头（最多 8 列）',
      }),
    ),
    rows: Type.Optional(
      Type.Array(Type.Array(Type.String()), {
        description: 'table 题的预填行，每行与 columns 对齐',
      }),
    ),
    fields: Type.Optional(
      Type.Array(
        Type.Object({
          label: Type.String({ description: '字段名，如：项目名称' }),
          value: Type.Optional(
            Type.String({ description: '按原话识别的预填值' }),
          ),
        }),
        { description: 'fields 题的短字段（最多 6 个）' },
      ),
    ),
    options: Type.Optional(
      Type.Array(
        Type.Object({
          label: Type.String({ description: '简短选项标题' }),
          value: Type.String({ description: '完整确认口径文本' }),
          impact: Type.Optional(
            Type.String({
              description: '工时或架构影响，如：标准复用 / +6h 定制',
            }),
          ),
        }),
        { description: '贴合当前业务场景的真实选项' },
      ),
    ),
  }),
  { description: '结构化业务确认问题' },
)
