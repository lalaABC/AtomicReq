import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { type AssetStatus, createIndustrySolution } from '../../api/client'
import { nextSolutionCode, type SolutionDetailTab } from './solutionsShared'

export function useCreateSolutionDialog(params: {
  solutionCount: number
  onCreated: (solutionId: string) => void
  setDetailTab: (tab: SolutionDetailTab) => void
  setNotice: (value: string | null) => void
  setActionError: (value: string | null) => void
}) {
  const { solutionCount, onCreated, setDetailTab, setNotice, setActionError } =
    params
  const queryClient = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const [newIndustry, setNewIndustry] = useState('')
  const [newCode, setNewCode] = useState('')
  const [newName, setNewName] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [newTerminals, setNewTerminals] = useState<string[]>(['Web 管理端'])
  const [newTechStack, setNewTechStack] = useState<string[]>([
    'React / TypeScript',
    'PostgreSQL',
  ])
  const [newStatus, setNewStatus] = useState<AssetStatus>('draft')

  const createMutation = useMutation({
    mutationFn: () =>
      createIndustrySolution({
        industry_name: newIndustry.trim(),
        code: newCode.trim().toUpperCase(),
        name: newName.trim(),
        description: newDescription.trim() || null,
        terminals: newTerminals,
        tech_stack: newTechStack,
        status: newStatus,
      }),
    onSuccess: async (created) => {
      setCreateOpen(false)
      onCreated(created.id)
      setDetailTab('modules')
      setNotice(`已新建行业方案 ${created.code} · ${created.name}`)
      setActionError(null)
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '新建行业方案失败')
    },
  })

  const openCreateDialog = () => {
    setNewCode(nextSolutionCode(solutionCount))
    setNewIndustry('')
    setNewName('')
    setNewDescription('')
    setNewTerminals(['Web 管理端'])
    setNewTechStack(['React / TypeScript', 'PostgreSQL'])
    setNewStatus('draft')
    setActionError(null)
    setCreateOpen(true)
  }

  const toggleSelection = (
    list: string[],
    value: string,
    setter: (next: string[]) => void,
  ) => {
    if (list.includes(value)) {
      setter(list.filter((item) => item !== value))
    } else {
      setter([...list, value])
    }
  }

  return {
    createOpen,
    setCreateOpen,
    newIndustry,
    setNewIndustry,
    newCode,
    setNewCode,
    newName,
    setNewName,
    newDescription,
    setNewDescription,
    newTerminals,
    setNewTerminals,
    newTechStack,
    setNewTechStack,
    newStatus,
    setNewStatus,
    createMutation,
    openCreateDialog,
    toggleSelection,
  }
}
