import type { KeyboardEvent } from 'react'

import { resolveOptions, type EditorSpec, type RawValue } from '@/components/data-table/data-table.editing'

interface DataTableCellEditorProps<TData> {
  spec: EditorSpec<TData>
  /** The row being edited, or null for a new row. */
  row: TData | null
  value: RawValue
  error?: string
  saving: boolean
  autoFocus: boolean
  /** Unique id for the control; the error message uses `${id}-error`. */
  id: string
  onChange: (value: RawValue) => void
  /** Enter saves, Escape cancels. */
  onSave: () => void
  onCancel: () => void
}

/** The control for one editable cell. Uses the table's theme variables. */
export function DataTableCellEditor<TData>({
  spec,
  row,
  value,
  error,
  saving,
  autoFocus,
  id,
  onChange,
  onSave,
  onCancel,
}: DataTableCellEditorProps<TData>) {
  const { editor, label } = spec
  const errorId = `${id}-error`
  const common = {
    id,
    name: spec.field,
    autoFocus,
    'aria-label': label,
    'aria-required': editor.required || undefined,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error ? errorId : undefined,
    'data-field': spec.field,
  } as const

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement | HTMLSelectElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      onSave()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      onCancel()
    }
  }

  let control
  if (editor.type === 'checkbox') {
    control = (
      <input
        {...common}
        type="checkbox"
        className="data-table__checkbox"
        checked={value === true}
        disabled={saving}
        onChange={(event) => onChange(event.target.checked)}
        onKeyDown={onKeyDown}
      />
    )
  } else if (editor.type === 'select') {
    const options = resolveOptions(editor, row)
    const text = typeof value === 'string' ? value : ''
    control = (
      <select
        {...common}
        className="data-table__input data-table__editor-input"
        value={text}
        disabled={saving}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      >
        <option value="">{editor.placeholder ?? 'Select…'}</option>
        {options.map((option) => (
          <option key={String(option.value)} value={String(option.value)}>
            {option.label}
          </option>
        ))}
      </select>
    )
  } else {
    const isNumber = editor.type === 'number'
    control = (
      <input
        {...common}
        type={editor.type}
        inputMode={isNumber ? 'decimal' : undefined}
        autoComplete={editor.type === 'password' ? 'new-password' : 'off'}
        className="data-table__input data-table__editor-input"
        value={typeof value === 'string' ? value : ''}
        placeholder={editor.placeholder}
        min={isNumber ? editor.min : undefined}
        max={isNumber ? editor.max : undefined}
        step={isNumber ? editor.step : undefined}
        maxLength={isNumber ? undefined : editor.maxLength}
        readOnly={saving}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
    )
  }

  return (
    <div className="data-table__editor" data-type={editor.type}>
      {control}
      {error && (
        <p id={errorId} className="data-table__editor-error">
          {error}
        </p>
      )}
    </div>
  )
}
