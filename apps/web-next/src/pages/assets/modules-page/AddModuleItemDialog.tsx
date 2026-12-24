import {
  Button,
  HStack,
  Spinner,
  StackItem,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { Selector } from '@astryxdesign/core/Selector'
import { MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import { useMemo } from 'react'
import type {
  ModuleVariantDetail,
  RequirementMode,
  SearchHit,
  SearchResponse,
} from '../../../api/client'
import { REQUIREMENT_MODE_OPTIONS } from './constants'

export function AddModuleItemDialog({
  addItemOpen,
  setAddItemOpen,
  atomSearchText,
  setAtomSearchText,
  atomSearchQuery,
  detail,
  selectedAtomId,
  setSelectedAtomId,
  newItemGroup,
  setNewItemGroup,
  newItemMode,
  setNewItemMode,
  addPending,
  onAdd,
}: {
  addItemOpen: boolean
  setAddItemOpen: (open: boolean) => void
  atomSearchText: string
  setAtomSearchText: (value: string) => void
  atomSearchQuery: { isPending: boolean; data: SearchResponse | undefined }
  detail: ModuleVariantDetail | undefined
  selectedAtomId: string
  setSelectedAtomId: (value: string) => void
  newItemGroup: string
  setNewItemGroup: (value: string) => void
  newItemMode: RequirementMode
  setNewItemMode: (value: RequirementMode) => void
  addPending: boolean
  onAdd: () => void
}) {
  const existingAtomIds = useMemo(
    () => new Set((detail?.items ?? []).map((item) => item.atom_id)),
    [detail],
  )
  const selectableAtoms = useMemo(() => {
    const hits: SearchHit[] = atomSearchQuery.data?.items ?? []
    return hits.filter((hit) => !existingAtomIds.has(hit.atom_id))
  }, [atomSearchQuery.data, existingAtomIds])

  return (
    <Dialog
      isOpen={addItemOpen}
      onOpenChange={setAddItemOpen}
      purpose="info"
      width="min(42rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="添加标准功能到当前模块变体"
          subtitle="从标准功能库检索并按分组归入"
          onOpenChange={setAddItemOpen}
        />
        <VStack gap={3} padding={4}>
          <TextInput
            label="检索标准功能"
            value={atomSearchText}
            onChange={setAtomSearchText}
            placeholder="输入功能编码或关键词过滤…"
            startIcon={MagnifyingGlassIcon}
            hasClear
          />
          {atomSearchQuery.isPending ? (
            <HStack hAlign="center" padding={4}>
              <Spinner label="正在检索标准功能库…" />
            </HStack>
          ) : selectableAtoms.length === 0 ? (
            <Banner
              status="info"
              title="未找到可添加的标准功能"
              description="换个关键词，或该功能已装配在本模块"
            />
          ) : (
            <Selector
              label="选择标准功能"
              value={selectedAtomId}
              onChange={setSelectedAtomId}
              options={selectableAtoms.map((hit) => ({
                value: hit.atom_id,
                label: `${hit.code} · ${hit.name}（${hit.estimate_total ?? 0}h）`,
              }))}
            />
          )}
          <HStack gap={3} wrap="wrap">
            <StackItem size="fill">
              <TextInput
                label="归属二级功能分组"
                value={newItemGroup}
                onChange={setNewItemGroup}
                placeholder="例如：在线下单与购物车"
                isRequired
              />
            </StackItem>
            <StackItem>
              <Selector
                label="装配策略"
                value={newItemMode}
                onChange={(value) => setNewItemMode(value as RequirementMode)}
                options={REQUIREMENT_MODE_OPTIONS}
              />
            </StackItem>
          </HStack>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setAddItemOpen(false)}
          />
          <Button
            label="确认添加"
            variant="primary"
            isLoading={addPending}
            isDisabled={!selectedAtomId || !newItemGroup.trim()}
            onClick={onAdd}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
