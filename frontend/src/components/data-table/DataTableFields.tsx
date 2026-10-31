import { useId, type ReactNode } from 'react'

/**
 * Theme-aware form fields for editors rendered inside the table's dialogs
 * (e.g. the duplicate editor). They use the table's CSS variables, so they
 * match light and dark themes like the rest of the table.
 */

interface FieldBase {
  label: string
  error?: string
  required?: boolean
  disabled?: boolean
  name?: string
}

function FieldShell({
  id,
  label,
  required,
  error,
  children,
}: {
  id: string
  label: string
  required?: boolean
  error?: string
  children: ReactNode
}) {
  return (
    <div className="data-table__field">
      <label className="data-table__field-label" htmlFor={id}>
        {label}
        {required && (
          <span className="data-table__required" aria-hidden="true">
            {' '}
            *
          </span>
        )}
      </label>
      {children}
      {error && (
        <p id={`${id}-error`} className="data-table__field-error">
          {error}
        </p>
      )}
    </div>
  )
}

export function DataTableTextField({
  label,
  value,
  onChange,
  error,
  required,
  disabled,
  name,
  type = 'text',
  inputMode,
  placeholder,
}: FieldBase & {
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'number' | 'date' | 'email'
  inputMode?: 'text' | 'decimal' | 'numeric' | 'email'
  placeholder?: string
}) {
  const id = useId()
  return (
    <FieldShell id={id} label={label} required={required} error={error}>
      <input
        id={id}
        name={name}
        type={type}
        inputMode={inputMode}
        placeholder={placeholder}
        className="data-table__input"
        value={value}
        readOnly={disabled}
        aria-required={required || undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
    </FieldShell>
  )
}

export function DataTableSelectField({
  label,
  value,
  onChange,
  options,
  error,
  required,
  disabled,
  name,
}: FieldBase & {
  value: string
  onChange: (value: string) => void
  options: ReadonlyArray<{ label: string; value: string }>
}) {
  const id = useId()
  return (
    <FieldShell id={id} label={label} required={required} error={error}>
      <select
        id={id}
        name={name}
        className="data-table__input"
        value={value}
        disabled={disabled}
        aria-required={required || undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FieldShell>
  )
}
