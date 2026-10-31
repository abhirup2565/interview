import { useId, useState, type FormEvent } from 'react'

import { Spinner } from '@/components/common/Spinner'
import type { DataTableDuplicateConfig } from '@/components/data-table/data-table.types'
import { DataTableDialog } from '@/components/data-table/DataTableDialog'

export interface DuplicateRequest<TData, TDraft> {
  original: TData
  draft: TDraft
  rowLabel: string
  returnFocus: HTMLElement | null
}

function errorMessage(caught: unknown) {
  return caught instanceof Error && caught.message ? caught.message : 'The copy could not be created. Please try again.'
}

/**
 * Review/edit a duplicate before it is saved. The page renders the fields
 * (`renderEditor`); this dialog owns the draft, validation, the saving state
 * (no double submits) and errors. It closes only after a successful save or
 * an explicit cancel; cancelling changes nothing.
 */
export function DataTableDuplicateDialog<TData, TDraft extends object>({
  request,
  config,
  container,
  onClose,
  onSaved,
}: {
  request: DuplicateRequest<TData, TDraft>
  config: DataTableDuplicateConfig<TData, TDraft>
  container: HTMLElement | null
  onClose: () => void
  onSaved: (draft: TDraft) => void
}) {
  const titleId = useId()
  const descriptionId = useId()
  const [draft, setDraft] = useState(request.draft)
  const [errors, setErrors] = useState<Partial<Record<string, string>>>({})
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string>()

  const errorCount = Object.values(errors).filter(Boolean).length

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (saving) return
    const found = config.validate?.(draft, request.original) ?? {}
    setErrors(found)
    if (Object.values(found).some(Boolean)) return

    setSaving(true)
    setSaveError(undefined)
    try {
      await config.onDuplicate(draft, request.original)
      onSaved(draft)
    } catch (caught) {
      setSaving(false)
      setSaveError(errorMessage(caught))
    }
  }

  return (
    <DataTableDialog
      container={container}
      labelledBy={titleId}
      describedBy={descriptionId}
      busy={saving}
      returnFocus={request.returnFocus}
      onDismiss={onClose}
    >
      <form onSubmit={submit} noValidate aria-busy={saving || undefined}>
        <h2 id={titleId} className="data-table__dialog-title">
          {config.title ?? 'Duplicate record'}
        </h2>
        <p id={descriptionId} className="data-table__dialog-message">
          Review the copy of {request.rowLabel}. Nothing is saved until you select{' '}
          {config.confirmLabel ?? 'Create copy'}.
        </p>

        <div className="data-table__form-grid">
          {config.renderEditor?.({
            draft,
            setDraft: (next) => setDraft((current) => (typeof next === 'function' ? next(current) : next)),
            setField: (field, value) => {
              setDraft((current) => ({ ...current, [field]: value }))
              setErrors((current) => ({ ...current, [field as string]: undefined }))
            },
            errors,
            saving,
            original: request.original,
          })}
        </div>

        {errorCount > 0 && (
          <p role="alert" className="data-table__dialog-error">
            Fix the {errorCount === 1 ? 'highlighted field' : `${errorCount} highlighted fields`} to continue.
          </p>
        )}
        {saveError && (
          <p role="alert" className="data-table__dialog-error">
            {saveError}
          </p>
        )}

        <div className="data-table__dialog-actions">
          <button
            type="button"
            className="data-table__button"
            onClick={() => !saving && onClose()}
            aria-disabled={saving || undefined}
          >
            Cancel
          </button>
          <button type="submit" className="data-table__button data-table__button--primary" aria-disabled={saving || undefined}>
            {saving && <Spinner label="Saving" />}
            {config.confirmLabel ?? 'Create copy'}
          </button>
        </div>
      </form>
    </DataTableDialog>
  )
}
