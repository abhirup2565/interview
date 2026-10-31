import { useCallback, type ChangeEventHandler } from 'react'

/** Native checkbox with support for the indeterminate ("some selected") state. */
export function DataTableCheckbox({
  checked,
  indeterminate = false,
  disabled = false,
  label,
  onChange,
}: {
  checked: boolean
  indeterminate?: boolean
  disabled?: boolean
  label: string
  onChange: ChangeEventHandler<HTMLInputElement>
}) {
  // `indeterminate` exists only as a DOM property, not an attribute.
  const setIndeterminate = useCallback(
    (input: HTMLInputElement | null) => {
      if (input) input.indeterminate = indeterminate
    },
    [indeterminate],
  )

  return (
    <input
      ref={setIndeterminate}
      type="checkbox"
      className="data-table__checkbox"
      aria-label={label}
      checked={checked}
      disabled={disabled}
      onChange={onChange}
    />
  )
}
