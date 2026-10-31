import type { ReactNode } from 'react'

import { toBadgeVariant } from '@/components/data-table/data-table.constants'
import type { DataTableBadgeVariant } from '@/components/data-table/data-table.types'
import { cn } from '@/lib/utils'

export function DataTableBadge({
  variant = 'default',
  className,
  children,
}: {
  variant?: DataTableBadgeVariant
  className?: string
  children: ReactNode
}) {
  return (
    <span className={cn('data-table-badge', className)} data-variant={toBadgeVariant(variant)}>
      {children}
    </span>
  )
}
