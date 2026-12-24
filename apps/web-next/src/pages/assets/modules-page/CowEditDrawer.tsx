import {
  Button,
  HStack,
  Layout,
  LayoutContent,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { RadioList, RadioListItem } from '@astryxdesign/core/RadioList'
import { Selector } from '@astryxdesign/core/Selector'
import { Switch } from '@astryxdesign/core/Switch'
import { TextArea } from '@astryxdesign/core/TextArea'
import type { Dispatch, SetStateAction } from 'react'
import type {
  AtomLineage,
  CowStrategy,
  ModuleVariantItemDetail,
  RequirementMode,
} from '../../../api/client'
import { REQUIREMENT_MODE_OPTIONS, ROLE_FIELDS } from './constants'
import type { EstimateDraft } from './helpers'
import { formatDays, formatHours } from './helpers'

export function CowEditDrawer({
  editingItem,
  onClose,
  atomLineageQuery,
  atomLineage,
  cowStrategy,
  setCowStrategy,
  cowNewCode,
  setCowNewCode,
  cowName,
  setCowName,
  cowStatement,
  setCowStatement,
  cowFeatureGroup,
  setCowFeatureGroup,
  cowRequirementMode,
  setCowRequirementMode,
  cowEstimate,
  setCowEstimate,
  cowClearOverride,
  setCowClearOverride,
  draftTotalHours,
  cowPending,
  onSubmit,
}: {
  editingItem: ModuleVariantItemDetail | null
  onClose: () => void
  atomLineageQuery: { isPending: boolean }
  atomLineage: AtomLineage | undefined
  cowStrategy: CowStrategy
  setCowStrategy: (value: CowStrategy) => void
  cowNewCode: string
  setCowNewCode: (value: string) => void
  cowName: string
  setCowName: (value: string) => void
  cowStatement: string
  setCowStatement: (value: string) => void
  cowFeatureGroup: string
  setCowFeatureGroup: (value: string) => void
  cowRequirementMode: RequirementMode
  setCowRequirementMode: (value: RequirementMode) => void
  cowEstimate: EstimateDraft
  setCowEstimate: Dispatch<SetStateAction<EstimateDraft>>
  cowClearOverride: boolean
  setCowClearOverride: (value: boolean) => void
  draftTotalHours: number
  cowPending: boolean
  onSubmit: () => void
}) {
  return (
    <Drawer
      isOpen={Boolean(editingItem)}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      label="模块内原地编辑标准功能"
      width={640}
    >
      <Layout
        header={
          <DrawerHeader
            title={
              editingItem
                ? `原地编辑 · ${editingItem.atom_code}`
                : '原地编辑标准功能'
            }
            onOpenChange={(open) => {
              if (!open) onClose()
            }}
          />
        }
        content={
          <LayoutContent>
            {editingItem && (
              <VStack gap={4}>
                {/* 顶部引用影响告警 */}
                {atomLineageQuery.isPending ? (
                  <Banner status="info" title="正在扫描全库引用影响…" />
                ) : atomLineage && atomLineage.reference_count > 1 ? (
                  <Banner
                    status="warning"
                    title={`引用影响告警：${atomLineage.atom_code} 正被 ${atomLineage.reference_count} 个模块变体共用`}
                    description={`共用：${atomLineage.module_variants.map((ref) => `${ref.code}（${ref.name}）`).join('、')}。建议策略 A 派生新变体。`}
                  />
                ) : (
                  <Banner
                    status="info"
                    title={`仅本模块引用 ${editingItem.atom_code}`}
                    description="可派生新变体，或升级母版"
                  />
                )}

                {/* 3 选 1 防污染落库策略 */}
                <RadioList
                  label="落库策略"
                  value={cowStrategy}
                  onChange={(value) => setCowStrategy(value as CowStrategy)}
                >
                  <RadioListItem
                    value="fork_variant"
                    label="策略 A · 派生新变体并替换本行（推荐）"
                    description="新建变体编码，只替换本模块此行"
                  />
                  <RadioListItem
                    value="update_master"
                    label="策略 B · 升级标准功能母版"
                    description={`重算 ${atomLineage?.reference_count ?? editingItem.shared_module_count} 个引用模块工时，不动历史快照`}
                  />
                  <RadioListItem
                    value="local_override"
                    label="策略 C · 仅本模块局部覆盖"
                    description="不写入标准库，仅改本模块分组与工时"
                  />
                </RadioList>

                <Divider />

                {cowStrategy === 'fork_variant' && (
                  <TextInput
                    label="新功能变体编码（留空自动生成）"
                    value={cowNewCode}
                    onChange={setCowNewCode}
                    placeholder={`留空将自动派生，例如 ${editingItem.atom_code}-V2`}
                  />
                )}

                {cowStrategy !== 'local_override' && (
                  <>
                    <TextInput
                      label="标准功能名称"
                      value={cowName}
                      onChange={setCowName}
                      isRequired
                    />
                    <TextArea
                      label="功能描述与交付边界"
                      value={cowStatement}
                      onChange={setCowStatement}
                      rows={3}
                    />
                  </>
                )}

                <HStack gap={3} wrap="wrap">
                  <StackItem size="fill">
                    <TextInput
                      label="二级功能分组"
                      value={cowFeatureGroup}
                      onChange={setCowFeatureGroup}
                      isRequired
                    />
                  </StackItem>
                  <StackItem>
                    <Selector
                      label="装配策略"
                      value={cowRequirementMode}
                      onChange={(value) =>
                        setCowRequirementMode(value as RequirementMode)
                      }
                      options={REQUIREMENT_MODE_OPTIONS}
                    />
                  </StackItem>
                </HStack>

                {cowStrategy === 'local_override' && (
                  <Switch
                    label="清除覆盖，恢复母版工时"
                    value={cowClearOverride}
                    onChange={setCowClearOverride}
                  />
                )}

                {!(cowStrategy === 'local_override' && cowClearOverride) && (
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      wrap="wrap"
                      gap={2}
                    >
                      <Text type="label" weight="semibold">
                        {cowStrategy === 'local_override'
                          ? '本模块五岗位工时覆盖'
                          : '五岗位直接复用工时'}
                      </Text>
                      <Text
                        type="supporting"
                        weight="semibold"
                        hasTabularNumbers
                      >
                        {`合计 ${formatHours(draftTotalHours)} / ${formatDays(draftTotalHours / 8)}`}
                      </Text>
                    </HStack>
                    <HStack gap={2} wrap="wrap">
                      {ROLE_FIELDS.map((field) => (
                        <StackItem key={field.key} size="fill">
                          <TextInput
                            label={field.label}
                            value={cowEstimate[field.key] ?? '0'}
                            onChange={(val) =>
                              setCowEstimate((prev) => ({
                                ...prev,
                                [field.key]: val,
                              }))
                            }
                          />
                        </StackItem>
                      ))}
                    </HStack>
                  </VStack>
                )}

                <Divider />

                <HStack hAlign="end" gap={2}>
                  <Button label="取消" variant="secondary" onClick={onClose} />
                  <Button
                    label={
                      cowStrategy === 'fork_variant'
                        ? '派生新变体并替换'
                        : cowStrategy === 'update_master'
                          ? '确认升级母版'
                          : '保存局部覆盖'
                    }
                    variant="primary"
                    isLoading={cowPending}
                    isDisabled={
                      cowStrategy !== 'local_override' && !cowName.trim()
                    }
                    onClick={onSubmit}
                  />
                </HStack>
              </VStack>
            )}
          </LayoutContent>
        }
      />
    </Drawer>
  )
}
