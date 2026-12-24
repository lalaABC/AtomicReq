import {
  Button,
  Card,
  EmptyState,
  Grid,
  Heading,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutHeader,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { ArrowPathIcon, PlusIcon } from '@heroicons/react/24/outline'
import { AddModuleItemDialog } from './modules-page/AddModuleItemDialog'
import { CowEditDrawer } from './modules-page/CowEditDrawer'
import { CreateModuleVariantDialog } from './modules-page/CreateModuleVariantDialog'
import { ModuleVariantDetail } from './modules-page/ModuleVariantDetail'
import { ModuleVariantSidebar } from './modules-page/ModuleVariantSidebar'
import { moduleStyles } from './modules-page/styles'
import { useModuleWorkspace } from './modules-page/useModuleWorkspace'

export function ModulesPage() {
  const {
    variantsQuery,
    variants,
    activeVariantCount,
    filteredVariants,
    keyword,
    setKeyword,
    statusFilter,
    setStatusFilter,
    activeVariantId,
    setSelectedVariantId,
    detailQuery,
    variantLineageQuery,
    atomLineageQuery,
    atomSearchQuery,
    createVariantMutation,
    deleteVariantMutation,
    addItemMutation,
    removeItemMutation,
    cowMutation,
    detailTab,
    setDetailTab,
    notice,
    setNotice,
    actionError,
    setActionError,
    createOpen,
    setCreateOpen,
    newCode,
    setNewCode,
    newName,
    setNewName,
    newDiffNote,
    setNewDiffNote,
    newTechStack,
    newStatus,
    setNewStatus,
    addItemOpen,
    setAddItemOpen,
    atomSearchText,
    setAtomSearchText,
    selectedAtomId,
    setSelectedAtomId,
    newItemGroup,
    setNewItemGroup,
    newItemMode,
    setNewItemMode,
    editingItem,
    setEditingItem,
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
    openCreateDialog,
    openCowDrawer,
    openAddItemDialog,
    toggleTechStack,
    detail,
    lineage,
    atomLineage,
    draftTotalHours,
  } = useModuleWorkspace()

  return (
    <Layout
      header={
        <LayoutHeader padding={4}>
          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={3}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Heading level={2}>功能模块库</Heading>
              <Text type="supporting" hasTabularNumbers>
                {`共 ${variants.length} 个变体 · 已启用 ${activeVariantCount} 个`}
              </Text>
            </HStack>
            <HStack gap={2} vAlign="center">
              <Button
                label="刷新"
                variant="ghost"
                size="sm"
                icon={<Icon icon={ArrowPathIcon} size="sm" />}
                onClick={() => {
                  void variantsQuery.refetch()
                  void detailQuery.refetch()
                  void variantLineageQuery.refetch()
                }}
              />
              <Button
                label="新建模块变体"
                variant="primary"
                size="sm"
                icon={<Icon icon={PlusIcon} size="sm" />}
                onClick={openCreateDialog}
              />
            </HStack>
          </HStack>
        </LayoutHeader>
      }
      content={
        <LayoutContent padding={4}>
          <VStack gap={3}>
            {notice && (
              <Banner
                status="success"
                title={notice}
                onDismiss={() => setNotice(null)}
              />
            )}
            {actionError && (
              <Banner
                status="error"
                title="操作受阻或失败"
                description={actionError}
                onDismiss={() => setActionError(null)}
              />
            )}
            {variantsQuery.isError && (
              <Banner
                status="error"
                title="功能模块库加载失败"
                description={
                  variantsQuery.error instanceof Error
                    ? variantsQuery.error.message
                    : '请稍后重试'
                }
              />
            )}

            {/* 主体左右分栏工作台：左模块变体目录 + 右选中模块工作区 */}
            <Grid gap={4} xstyle={moduleStyles.workspaceGrid}>
              {/* 左栏：模块变体目录 */}
              <ModuleVariantSidebar
                variantsQuery={variantsQuery}
                variants={variants}
                filteredVariants={filteredVariants}
                keyword={keyword}
                setKeyword={setKeyword}
                statusFilter={statusFilter}
                setStatusFilter={setStatusFilter}
                activeVariantId={activeVariantId}
                setSelectedVariantId={setSelectedVariantId}
              />

              {/* 右栏：选中模块工作区 */}
              {!activeVariantId ? (
                <Card padding={4}>
                  <EmptyState
                    title="请选择左侧模块变体"
                    description="从左侧选择模块变体查看明细"
                  />
                </Card>
              ) : (
                <ModuleVariantDetail
                  detailQuery={detailQuery}
                  detail={detail}
                  detailTab={detailTab}
                  setDetailTab={setDetailTab}
                  lineage={lineage}
                  variantLineageQuery={variantLineageQuery}
                  deletePending={deleteVariantMutation.isPending}
                  onDelete={(id) => deleteVariantMutation.mutate(id)}
                  onOpenAddItem={openAddItemDialog}
                  onEditItem={openCowDrawer}
                  onRemoveItem={(itemId) => removeItemMutation.mutate(itemId)}
                  removePending={removeItemMutation.isPending}
                />
              )}
            </Grid>
          </VStack>

          {/* COW 原地编辑滑出抽屉 */}
          <CowEditDrawer
            editingItem={editingItem}
            onClose={() => setEditingItem(null)}
            atomLineageQuery={atomLineageQuery}
            atomLineage={atomLineage}
            cowStrategy={cowStrategy}
            setCowStrategy={setCowStrategy}
            cowNewCode={cowNewCode}
            setCowNewCode={setCowNewCode}
            cowName={cowName}
            setCowName={setCowName}
            cowStatement={cowStatement}
            setCowStatement={setCowStatement}
            cowFeatureGroup={cowFeatureGroup}
            setCowFeatureGroup={setCowFeatureGroup}
            cowRequirementMode={cowRequirementMode}
            setCowRequirementMode={setCowRequirementMode}
            cowEstimate={cowEstimate}
            setCowEstimate={setCowEstimate}
            cowClearOverride={cowClearOverride}
            setCowClearOverride={setCowClearOverride}
            draftTotalHours={draftTotalHours}
            cowPending={cowMutation.isPending}
            onSubmit={() => cowMutation.mutate()}
          />

          {/* 新建模块变体弹窗 */}
          <CreateModuleVariantDialog
            createOpen={createOpen}
            setCreateOpen={setCreateOpen}
            newCode={newCode}
            setNewCode={setNewCode}
            newName={newName}
            setNewName={setNewName}
            newDiffNote={newDiffNote}
            setNewDiffNote={setNewDiffNote}
            newTechStack={newTechStack}
            newStatus={newStatus}
            setNewStatus={setNewStatus}
            toggleTechStack={toggleTechStack}
            createPending={createVariantMutation.isPending}
            onCreate={() => createVariantMutation.mutate()}
          />

          {/* 添加标准功能到模块变体弹窗 */}
          <AddModuleItemDialog
            addItemOpen={addItemOpen}
            setAddItemOpen={setAddItemOpen}
            atomSearchText={atomSearchText}
            setAtomSearchText={setAtomSearchText}
            atomSearchQuery={atomSearchQuery}
            detail={detail}
            selectedAtomId={selectedAtomId}
            setSelectedAtomId={setSelectedAtomId}
            newItemGroup={newItemGroup}
            setNewItemGroup={setNewItemGroup}
            newItemMode={newItemMode}
            setNewItemMode={setNewItemMode}
            addPending={addItemMutation.isPending}
            onAdd={() => addItemMutation.mutate()}
          />
        </LayoutContent>
      }
    />
  )
}
