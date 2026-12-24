import { type TableColumn, Text, TextInput } from '@astryxdesign/core'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { SolutionFeatureRow, SolutionRowsUpdater } from './types'

export function buildSolutionFeatureColumns({
  solutionRows,
  setSolutionRows,
  syncSolutionRowHoursToEstimate,
  reuseFactor,
}: {
  solutionRows: SolutionFeatureRow[]
  setSolutionRows: (updater: SolutionRowsUpdater) => void
  syncSolutionRowHoursToEstimate: (rows: SolutionFeatureRow[]) => void
  reuseFactor: number
}): TableColumn<SolutionFeatureRow>[] {
  return [
    {
      key: 'included',
      header: '纳入',
      width: pixel(64),
      renderCell: (row) => (
        <CheckboxInput
          label={`纳入 ${row.featureName}`}
          isLabelHidden
          value={row.included}
          onChange={(checked) => {
            const next = solutionRows.map((item) =>
              item.id === row.id ? { ...item, included: checked } : item,
            )
            setSolutionRows(next)
            syncSolutionRowHoursToEstimate(next)
          }}
        />
      ),
    },
    {
      key: 'moduleName',
      header: '一级模块',
      width: proportional(1, { minWidth: 110 }),
      renderCell: (row) => (
        <TextInput
          label="一级模块"
          isLabelHidden
          size="sm"
          value={row.moduleName}
          onChange={(val) =>
            setSolutionRows((prev) =>
              prev.map((item) =>
                item.id === row.id ? { ...item, moduleName: val } : item,
              ),
            )
          }
        />
      ),
    },
    {
      key: 'featureGroup',
      header: '二级功能分组',
      width: proportional(1, { minWidth: 110 }),
      renderCell: (row) => (
        <TextInput
          label="二级功能分组"
          isLabelHidden
          size="sm"
          value={row.featureGroup}
          onChange={(val) =>
            setSolutionRows((prev) =>
              prev.map((item) =>
                item.id === row.id ? { ...item, featureGroup: val } : item,
              ),
            )
          }
        />
      ),
    },
    {
      key: 'featureName',
      header: '三级标准功能',
      width: proportional(1.6, { minWidth: 160 }),
      renderCell: (row) => (
        <TextInput
          label="三级标准功能"
          isLabelHidden
          size="sm"
          value={row.featureName}
          onChange={(val) =>
            setSolutionRows((prev) =>
              prev.map((item) =>
                item.id === row.id ? { ...item, featureName: val } : item,
              ),
            )
          }
        />
      ),
    },
    {
      key: 'hours',
      header: '实评工时 (h)',
      width: pixel(112),
      align: 'end',
      renderCell: (row) => (
        <TextInput
          label="实评工时"
          isLabelHidden
          size="sm"
          value={String(row.hours)}
          onChange={(val) => {
            const parsed = Number(val)
            const safe = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0
            const next = solutionRows.map((item) =>
              item.id === row.id ? { ...item, hours: safe } : item,
            )
            setSolutionRows(next)
            syncSolutionRowHoursToEstimate(next)
          }}
        />
      ),
    },
    {
      key: 'reuseHours',
      header: '复用工时 (h)',
      width: pixel(104),
      align: 'end',
      renderCell: (row) => (
        <Text type="supporting" hasTabularNumbers>
          {row.included ? (row.hours * reuseFactor).toFixed(1) : '0.0'} h
        </Text>
      ),
    },
  ]
}
