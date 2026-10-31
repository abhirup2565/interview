import { useId, useRef, useState, type ReactNode } from 'react'

import { Spinner } from '@/components/common/Spinner'
import { DataTableDialog } from '@/components/data-table/DataTableDialog'

export interface ConfirmRequest {
  title: string
  message: ReactNode
  confirmLabel: string
  cancelLabel: string
  danger: boolean
  run: () => void | Promise<void>
  /** Focus goes back here when the dialog closes. */
  returnFocus: HTMLElement | null
}

/**
 * Modal confirmation. Focus starts on Cancel (the safe choice). The action
 * runs only after Confirm; while it runs, the dialog can't be dismissed and
 * Confirm can't be pressed twice. A failure keeps the dialog open with the error.
 */
export function DataTableConfirmDialog({
  request,
  container,
  onClose,
}: {
  request: ConfirmRequest
  container: HTMLElement | null
  onClose: () => void
}) {
  const titleId = useId()
  const messageId = useId()
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string>()

  const confirm = async () => {
    if (pending) return
    setPending(true)
    setError(undefined)
    try {
      await request.run()
      onClose()
    } catch (caught) {
      setPending(false)
      setError(caught instanceof Error && caught.message ? caught.message : 'Something went wrong. Please try again.')
    }
  }

  return (
    <DataTableDialog
      container={container}
      role="alertdialog"
      labelledBy={titleId}
      describedBy={messageId}
      busy={pending}
      initialFocusRef={cancelRef}
      returnFocus={request.returnFocus}
      onDismiss={onClose}
    >
      <h2 id={titleId} className="data-table__dialog-title">
        {request.title}
      </h2>
      <div id={messageId} className="data-table__dialog-message">
        {request.message}
      </div>
      {error && (
        <p role="alert" className="data-table__dialog-error">
          {error}
        </p>
      )}
      {/* While working, buttons are aria-disabled (not `disabled`): a disabled
          button drops focus to the page, which would break Escape and Tab. */}
      <div className="data-table__dialog-actions">
        <button
          ref={cancelRef}
          type="button"
          className="data-table__button"
          onClick={() => !pending && onClose()}
          aria-disabled={pending || undefined}
        >
          {request.cancelLabel}
        </button>
        <button
          type="button"
          className={request.danger ? 'data-table__button data-table__button--danger' : 'data-table__button data-table__button--primary'}
          onClick={confirm}
          aria-disabled={pending || undefined}
        >
          {pending && <Spinner label="Working" />}
          {request.confirmLabel}
        </button>
      </div>
    </DataTableDialog>
  )
}
