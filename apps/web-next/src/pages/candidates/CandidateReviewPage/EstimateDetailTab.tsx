import {
  Button,
  Grid,
  HStack,
  Table,
  type TableColumn,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { List, ListItem } from '@astryxdesign/core/List'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ROLE_FIELDS } from './constants'
import type {
  RoleEstimate,
  RoleKey,
  SolutionFeatureRow,
  SolutionRowsUpdater,
} from './types'

export function EstimateDetailTab({
  roleEstimate,
  reuseFactor,
  isPatchPending,
  handleSaveRoleEstimate,
  updateRoleValue,
  showSolutionTable,
  solutionRows,
  solutionFeatureColumns,
  setSolutionRows,
  syncSolutionRowHoursToEstimate,
  statementDraft,
  setStatementDraft,
  acceptanceList,
}: {
  roleEstimate: RoleEstimate
  reuseFactor: number
  isPatchPending: boolean
  handleSaveRoleEstimate: () => void
  updateRoleValue: (role: RoleKey, raw: string) => void
  showSolutionTable: boolean
  solutionRows: SolutionFeatureRow[]
  solutionFeatureColumns: TableColumn<SolutionFeatureRow>[]
  setSolutionRows: (updater: SolutionRowsUpdater) => void
  syncSolutionRowHoursToEstimate: (rows: SolutionFeatureRow[]) => void
  statementDraft: string
  setStatementDraft: (val: string) => void
  acceptanceList: string[]
}) {
  return (
    <VStack gap={4}>
      {/* 五岗位复用工时原地编辑 */}
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <VStack gap={1}>
            <Text type="body" weight="semibold">
              五岗位工时核定
            </Text>
            <Text type="supporting">
              按 {Math.round(reuseFactor * 100)}% 复用系数折算复用工时
            </Text>
          </VStack>
          <Button
            label="保存工时与说明"
            size="sm"
            variant="secondary"
            isLoading={isPatchPending}
            onClick={handleSaveRoleEstimate}
          />
        </HStack>

        <Grid columns={{ minWidth: 120, max: 5, repeat: 'fit' }} gap={2}>
          {ROLE_FIELDS.map((role) => (
            <VStack key={role.key} gap={1}>
              <TextInput
                label={role.label}
                size="sm"
                value={String(roleEstimate[role.key])}
                onChange={(val) => updateRoleValue(role.key, val)}
              />
              <Text type="supporting" hasTabularNumbers>
                复用 {(roleEstimate[role.key] * reuseFactor).toFixed(1)} h
              </Text>
            </VStack>
          ))}
        </Grid>
      </VStack>

      {/* 整案包三级清单表（如有） */}
      {showSolutionTable && (
        <>
          <Divider />
          <VStack gap={2}>
            <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
              <Text type="body" weight="semibold">
                整案包三级清单
              </Text>
              <Button
                label="+ 人工补一条功能"
                size="sm"
                variant="secondary"
                onClick={() => {
                  const next: SolutionFeatureRow[] = [
                    ...solutionRows,
                    {
                      id: `sf-${Date.now()}`,
                      included: true,
                      moduleName: solutionRows[0]?.moduleName || '核心业务模块',
                      featureGroup:
                        solutionRows[0]?.featureGroup || '补充功能分组',
                      featureName: '新补充标准功能',
                      hours: 8,
                    },
                  ]
                  setSolutionRows(next)
                  syncSolutionRowHoursToEstimate(next)
                }}
              />
            </HStack>
            <Table
              data={solutionRows}
              columns={solutionFeatureColumns}
              idKey="id"
              density="compact"
            />
          </VStack>
        </>
      )}

      <Divider />

      {/* 脱敏后的标准能力说明与验收标准 */}
      <VStack gap={3}>
        <TextArea
          label="脱敏后的标准能力说明"
          value={statementDraft}
          onChange={setStatementDraft}
          rows={2}
        />

        <VStack gap={1}>
          <Text type="supporting" weight="semibold">
            验收标准清单（{acceptanceList.length} 条）
          </Text>
          {acceptanceList.length > 0 ? (
            <List listStyle="decimal" edge="flush" density="compact">
              {acceptanceList.map((line, index) => (
                <ListItem
                  // biome-ignore lint/suspicious/noArrayIndexKey: 只读静态清单无重排无内部状态，行内容可能重复，下标参与 key 保证唯一
                  key={`${index}-${line}`}
                  label={<Text type="supporting">{line}</Text>}
                />
              ))}
            </List>
          ) : (
            <Text type="supporting">暂无，可在 AI 辅助微调页签生成</Text>
          )}
        </VStack>
      </VStack>
    </VStack>
  )
}
