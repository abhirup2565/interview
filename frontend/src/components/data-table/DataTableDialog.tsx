import { useEffect, useRef, type KeyboardEvent, type ReactNode, type RefObject } from 'react'
import { createPortal } from 'react-dom'

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * The table's one modal dialog. Handles the portal, overlay, focus trap,
 * Escape/backdrop dismissal (ignored while `busy`), initial focus and focus
 * return. Used by the confirmation and duplicate dialogs.
 */
export function DataTableDialog({
  container,
  role = 'dialog',
  labelledBy,
  describedBy,
  busy = false,
  initialFocusRef,
  returnFocus,
  onDismiss,
  children,
}: {
  /** Portal target: the table root, so the dialog inherits the theme variables. */
  container: HTMLElement | null
  role?: 'dialog' | 'alertdialog'
  labelledBy: string
  describedBy?: string
  busy?: boolean
  /** Element focused on open; defaults to the first focusable element. */
  initialFocusRef?: RefObject<HTMLElement | null>
  /** Focus goes back here on close (falls back to the table if it's gone). */
  returnFocus: HTMLElement | null
  onDismiss: () => void
  children: ReactNode
}) {
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const target = initialFocusRef?.current ?? dialogRef.current?.querySelector<HTMLElement>(FOCUSABLE)
    target?.focus()
    return () => {
      // The trigger can be gone (e.g. its row was just deleted): fall back to
      // the table's scroll area so keyboard users stay in the table.
      if (returnFocus?.isConnected) returnFocus.focus()
      else container?.querySelector<HTMLElement>('.data-table__scroll')?.focus()
    }
    // Run once per open dialog.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const dismiss = () => {
    if (!busy) onDismiss()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    event.stopPropagation()
    if (event.key === 'Escape') {
      event.preventDefault()
      dismiss()
      return
    }
    if (event.key !== 'Tab' || !dialogRef.current) return
    // Keep Tab inside the dialog.
    const focusable = [...dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
    if (focusable.length === 0) return
    const first = focusable[0]!
    const last = focusable[focusable.length - 1]!
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return createPortal(
    // Clicks inside must not reach the table row this was opened from (React
    // events bubble through portals).
    <div
      className="data-table__overlay"
      onClick={(event) => event.stopPropagation()}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) dismiss()
      }}
    >
      <div
        ref={dialogRef}
        role={role}
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        aria-busy={busy || undefined}
        className="data-table__dialog"
        // Focusable, so clicking the dialog's text keeps focus (and Escape/Tab handling) inside.
        tabIndex={-1}
        onKeyDown={onKeyDown}
      >
        {children}
      </div>
    </div>,
    container ?? document.body,
  )
}
