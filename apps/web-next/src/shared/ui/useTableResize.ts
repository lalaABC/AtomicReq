import {
  type TableColumn,
  useTableColumnResize,
} from '@astryxdesign/core/Table'
import { useCallback, useState } from 'react'

const STORAGE_PREFIX = 'atomicreq_table_widths_'

function readStoredWidths(storageKey: string): Record<string, number> {
  if (typeof window === 'undefined') return {}
  try {
    const raw = window.localStorage.getItem(`${STORAGE_PREFIX}${storageKey}`)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {}
    }
    const sanitized: Record<string, number> = {}
    for (const [key, value] of Object.entries(parsed)) {
      if (
        typeof value === 'number' &&
        Number.isFinite(value) &&
        value >= 48 &&
        value <= 1600
      ) {
        sanitized[key] = Math.round(value)
      }
    }
    return sanitized
  } catch {
    return {}
  }
}

function writeStoredWidths(
  storageKey: string,
  widths: Record<string, number>,
): void {
  if (typeof window === 'undefined') return
  try {
    const fullKey = `${STORAGE_PREFIX}${storageKey}`
    if (Object.keys(widths).length === 0) {
      window.localStorage.removeItem(fullKey)
    } else {
      window.localStorage.setItem(fullKey, JSON.stringify(widths))
    }
  } catch {
    // 忽略受限环境存储异常
  }
}

/**
 * 为标准数据表格提供可拖拽列宽能力，并按页面标识持久化到本地存储。
 * 复用 Astryx 官方 useTableColumnResize，兼容比例列与像素列混合布局。
 */
export function useTableResize<T extends Record<string, unknown>>(
  storageKey: string,
  columns: TableColumn<T>[],
) {
  const [columnWidths, setColumnWidths] = useState<Record<string, number>>(() =>
    readStoredWidths(storageKey),
  )

  const handleResizeEnd = useCallback(
    (updates: Record<string, number>) => {
      setColumnWidths((prev) => {
        const next = { ...prev, ...updates }
        writeStoredWidths(storageKey, next)
        return next
      })
    },
    [storageKey],
  )

  const resetWidths = useCallback(() => {
    setColumnWidths({})
    writeStoredWidths(storageKey, {})
  }, [storageKey])

  const columnResize = useTableColumnResize<T>({
    columnWidths,
    columns: columns as unknown as TableColumn<Record<string, unknown>>[],
    minWidth: 64,
    onColumnResizeEnd: handleResizeEnd,
  })

  return {
    columnResize,
    resetWidths,
    hasCustomWidths: Object.keys(columnWidths).length > 0,
  }
}
