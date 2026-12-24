import { Button, HStack, TextInput, VStack } from '@astryxdesign/core'
import { colorVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import { useState } from 'react'
import type { ConfirmationQuestionState } from './constants'
import type { QuestionCardSubmit } from './questionCards'

const tableStyles = stylex.create({
  table: { width: '100%', borderCollapse: 'collapse' },
  th: {
    fontSize: 12,
    color: colorVars['--color-text-secondary'],
    textAlign: 'start',
    fontWeight: 500,
    paddingBlock: 6,
    paddingInline: 8,
    borderBottomWidth: 1,
    borderBottomStyle: 'solid',
    borderBottomColor: colorVars['--color-border'],
  },
  td: {
    borderBottomWidth: 1,
    borderBottomStyle: 'solid',
    borderBottomColor: colorVars['--color-border'],
    paddingBlock: 2,
    paddingInline: 2,
  },
  input: {
    width: '100%',
    border: 'none',
    background: 'transparent',
    fontSize: 13,
    paddingBlock: 7,
    paddingInline: 8,
    outline: 'none',
  },
  action: { width: 36, textAlign: 'center' },
  del: {
    border: 'none',
    background: 'transparent',
    color: colorVars['--color-text-secondary'],
    cursor: 'pointer',
    paddingBlock: 4,
    paddingInline: 10,
  },
})

export function FieldsForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const fields = item.fields ?? []
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(fields.map((field) => [field.label, field.value ?? ''])),
  )

  return (
    <VStack gap={2}>
      {fields.map((field) => (
        <TextInput
          key={field.label}
          label={field.label}
          size="sm"
          width="100%"
          isDisabled={busy}
          value={values[field.label] ?? ''}
          onChange={(value) =>
            setValues((previous) => ({ ...previous, [field.label]: value }))
          }
        />
      ))}
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Button
          label="确认项目信息"
          size="sm"
          variant="primary"
          isDisabled={busy || fields.length === 0}
          onClick={() =>
            onAnswer(
              item,
              fields
                .map((field) => `${field.label}：${values[field.label] ?? ''}`)
                .join('；'),
            )
          }
        />
      </HStack>
    </VStack>
  )
}

type TableRow = { id: string; cells: string[] }

export function TableForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const columns = item.columns ?? []
  const [rows, setRows] = useState<TableRow[]>(() =>
    item.rows?.length
      ? item.rows.map((row, index) => ({
          id: `row-${index}`,
          cells: [...row],
        }))
      : [{ id: 'row-0', cells: columns.map(() => '') }],
  )

  const setCell = (id: string, columnIndex: number, value: string) => {
    setRows((previous) =>
      previous.map((row) =>
        row.id === id
          ? {
              ...row,
              cells: row.cells.map((cell, position) =>
                position === columnIndex ? value : cell,
              ),
            }
          : row,
      ),
    )
  }

  return (
    <>
      <VStack gap={2} style={{ minWidth: 0 }}>
        <table {...stylex.props(tableStyles.table)}>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column} {...stylex.props(tableStyles.th)}>
                  {column}
                </th>
              ))}
              <th {...stylex.props(tableStyles.action)} />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                {columns.map((column, columnIndex) => (
                  <td key={column} {...stylex.props(tableStyles.td)}>
                    <input
                      type="text"
                      value={row.cells[columnIndex] ?? ''}
                      disabled={busy}
                      onChange={(event) =>
                        setCell(row.id, columnIndex, event.target.value)
                      }
                      {...stylex.props(tableStyles.input)}
                    />
                  </td>
                ))}
                <td {...stylex.props(tableStyles.td, tableStyles.action)}>
                  <button
                    type="button"
                    aria-label="删除该行"
                    disabled={busy || rows.length <= 1}
                    onClick={() =>
                      setRows((previous) =>
                        previous.filter((item) => item.id !== row.id),
                      )
                    }
                    {...stylex.props(tableStyles.del)}
                  >
                    ×
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </VStack>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Button
          label="添加一行"
          size="sm"
          variant="secondary"
          isDisabled={busy}
          onClick={() =>
            setRows((previous) => [
              ...previous,
              {
                id: `row-${Date.now()}-${previous.length}`,
                cells: columns.map(() => ''),
              },
            ])
          }
        />
        <Button
          label="确认提交"
          size="sm"
          variant="primary"
          isDisabled={busy}
          onClick={() =>
            onAnswer(
              item,
              rows
                .map((row) =>
                  row.cells
                    .map((cell) => cell.trim())
                    .filter(Boolean)
                    .join(' '),
                )
                .filter(Boolean)
                .join('；'),
            )
          }
        />
      </HStack>
    </>
  )
}
