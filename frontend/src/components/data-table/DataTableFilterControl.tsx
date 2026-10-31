import { useId, useState, type ReactNode } from 'react'

import { normalizeSearch } from '@/components/data-table/data-table.filters'
import type {
  DataTableFilterConfig,
  DataTableFilterValue,
  DataTableNumberOperator,
} from '@/components/data-table/data-table.types'
import { useSyncedDraft } from '@/components/data-table/use-synced-draft'
import { useDebouncedCallback } from '@/hooks/useDebouncedCallback'

export interface FilterControlProps {
  label: string
  config: DataTableFilterConfig
  value: DataTableFilterValue | undefined
  onChange: (value: DataTableFilterValue | undefined) => void
  /** Delay for typed input (text and number filters). */
  debounceMs: number
}

function Field({
  label,
  htmlFor,
  active,
  onClear,
  error,
  errorId,
  children,
}: {
  label: string
  htmlFor?: string
  active: boolean
  onClear: () => void
  error?: string
  errorId?: string
  children: ReactNode
}) {
  return (
    <div className="data-table__field">
      <div className="data-table__field-header">
        {htmlFor ? (
          <label className="data-table__field-label" htmlFor={htmlFor}>
            {label}
          </label>
        ) : (
          <span className="data-table__field-label">{label}</span>
        )}
        {active && (
          <button type="button" className="data-table__link-button" onClick={onClear} aria-label={`Clear ${label} filter`}>
            Clear
          </button>
        )}
      </div>
      {children}
      {error && (
        <p id={errorId} className="data-table__field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}

function TextFilter({ label, config, value, onChange, debounceMs }: FilterControlProps & { config: { type: 'text' } }) {
  const id = useId()
  const committed = value?.type === 'text' ? value.value : ''
  const [draft, setDraft] = useSyncedDraft(committed, (a, b) => normalizeSearch(a) === normalizeSearch(b))
  const match = config.type === 'text' ? (config.match ?? 'contains') : 'contains'
  const commit = useDebouncedCallback((text: string) => {
    onChange(normalizeSearch(text) ? { type: 'text', value: text.trim(), match } : undefined)
  }, debounceMs)

  return (
    <Field
      label={label}
      htmlFor={id}
      active={committed !== ''}
      onClear={() => {
        commit.cancel()
        setDraft('')
        onChange(undefined)
      }}
    >
      <input
        id={id}
        type="search"
        className="data-table__input"
        placeholder={config.type === 'text' ? config.placeholder : undefined}
        value={draft}
        onChange={(event) => {
          setDraft(event.target.value)
          commit.run(event.target.value)
        }}
      />
    </Field>
  )
}

function SelectFilter({ label, config, value, onChange }: FilterControlProps) {
  const id = useId()
  if (config.type !== 'select') return null
  const selected = value?.type === 'select' ? value.value : ''
  return (
    <Field label={label} htmlFor={id} active={selected !== ''} onClear={() => onChange(undefined)}>
      <select
        id={id}
        className="data-table__input"
        value={selected}
        onChange={(event) => onChange(event.target.value ? { type: 'select', value: event.target.value } : undefined)}
      >
        <option value="">{config.allLabel ?? 'All'}</option>
        {config.options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
  )
}

const OPERATORS: { value: DataTableNumberOperator; label: string }[] = [
  { value: 'eq', label: 'Equals' },
  { value: 'gt', label: 'Greater than' },
  { value: 'lt', label: 'Less than' },
  { value: 'between', label: 'Between' },
]

interface NumberDraft {
  operator: DataTableNumberOperator
  value: string
  min: string
  max: string
}

function toNumberDraft(value: DataTableFilterValue | undefined, fallback: DataTableNumberOperator): NumberDraft {
  if (value?.type !== 'number') return { operator: fallback, value: '', min: '', max: '' }
  const text = (n: number | undefined) => (n === undefined ? '' : String(n))
  return { operator: value.operator, value: text(value.value), min: text(value.min), max: text(value.max) }
}

/** '' → undefined (no bound); anything else must be a finite number. */
function parseNumber(text: string): { ok: true; value: number | undefined } | { ok: false } {
  if (text.trim() === '') return { ok: true, value: undefined }
  const number = Number(text)
  return Number.isFinite(number) ? { ok: true, value: number } : { ok: false }
}

function sameNumberDraft(a: NumberDraft, b: NumberDraft) {
  const same = (x: string, y: string) => x.trim() === y.trim() || Number(x) === Number(y)
  return a.operator === b.operator && same(a.value, b.value) && same(a.min, b.min) && same(a.max, b.max)
}

function NumberFilter({ label, config, value, onChange, debounceMs }: FilterControlProps) {
  const id = useId()
  const errorId = `${id}-error`
  // Keep the chosen operator even while no number is entered yet.
  const [operator, setOperator] = useState<DataTableNumberOperator>(value?.type === 'number' ? value.operator : 'eq')
  const committed = toNumberDraft(value, operator)
  const [draft, setDraft] = useSyncedDraft(committed, sameNumberDraft)
  const [error, setError] = useState<string>()

  const apply = (next: NumberDraft) => {
    if (next.operator === 'between') {
      const min = parseNumber(next.min)
      const max = parseNumber(next.max)
      if (!min.ok || !max.ok) return setError('Enter a valid number')
      if (min.value !== undefined && max.value !== undefined && min.value > max.value) {
        return setError('Minimum is greater than maximum')
      }
      setError(undefined)
      onChange(
        min.value === undefined && max.value === undefined
          ? undefined
          : { type: 'number', operator: 'between', min: min.value, max: max.value },
      )
      return
    }
    const parsed = parseNumber(next.value)
    if (!parsed.ok) return setError('Enter a valid number')
    setError(undefined)
    onChange(parsed.value === undefined ? undefined : { type: 'number', operator: next.operator, value: parsed.value })
  }
  const commit = useDebouncedCallback(apply, debounceMs)

  const update = (patch: Partial<NumberDraft>, immediate = false) => {
    const next = { ...draft, ...patch }
    setDraft(next)
    if (immediate) {
      commit.cancel()
      apply(next)
    } else commit.run(next)
  }

  const numberProps = {
    type: 'number' as const,
    inputMode: 'decimal' as const,
    className: 'data-table__input',
    min: config.type === 'number' ? config.min : undefined,
    max: config.type === 'number' ? config.max : undefined,
    step: config.type === 'number' ? (config.step ?? 'any') : 'any',
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error ? errorId : undefined,
  }

  return (
    <Field
      label={label}
      active={value !== undefined}
      error={error}
      errorId={errorId}
      onClear={() => {
        commit.cancel()
        setError(undefined)
        setDraft({ operator: draft.operator, value: '', min: '', max: '' })
        onChange(undefined)
      }}
    >
      <div className="data-table__field-row">
        <select
          aria-label={`${label} comparison`}
          className="data-table__input data-table__input--operator"
          value={draft.operator}
          onChange={(event) => {
            const nextOperator = event.target.value as DataTableNumberOperator
            setOperator(nextOperator)
            update({ operator: nextOperator }, true)
          }}
        >
          {OPERATORS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        {draft.operator === 'between' ? (
          <>
            <input
              {...numberProps}
              aria-label={`${label} minimum`}
              placeholder="Min"
              value={draft.min}
              onChange={(event) => update({ min: event.target.value })}
            />
            <input
              {...numberProps}
              aria-label={`${label} maximum`}
              placeholder="Max"
              value={draft.max}
              onChange={(event) => update({ max: event.target.value })}
            />
          </>
        ) : (
          <input
            {...numberProps}
            id={id}
            aria-label={`${label} value`}
            placeholder="Value"
            value={draft.value}
            onChange={(event) => update({ value: event.target.value })}
          />
        )}
      </div>
    </Field>
  )
}

function DateRangeFilter({ label, config, value, onChange }: FilterControlProps) {
  const id = useId()
  const errorId = `${id}-error`
  const committed = { from: value?.type === 'dateRange' ? (value.from ?? '') : '', to: value?.type === 'dateRange' ? (value.to ?? '') : '' }
  const [draft, setDraft] = useSyncedDraft(committed, (a, b) => a.from === b.from && a.to === b.to)
  const [error, setError] = useState<string>()

  const update = (patch: Partial<{ from: string; to: string }>) => {
    const next = { ...draft, ...patch }
    setDraft(next)
    // <input type="date"> always yields YYYY-MM-DD or ''.
    if (next.from && next.to && next.from > next.to) {
      setError('Start date is after end date')
      return
    }
    setError(undefined)
    onChange(
      next.from || next.to
        ? { type: 'dateRange', from: next.from || undefined, to: next.to || undefined }
        : undefined,
    )
  }

  const dateProps = {
    type: 'date' as const,
    className: 'data-table__input',
    min: config.type === 'dateRange' ? config.min : undefined,
    max: config.type === 'dateRange' ? config.max : undefined,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error ? errorId : undefined,
  }

  return (
    <Field
      label={label}
      active={value !== undefined}
      error={error}
      errorId={errorId}
      onClear={() => {
        setError(undefined)
        setDraft({ from: '', to: '' })
        onChange(undefined)
      }}
    >
      <div className="data-table__field-row">
        <input {...dateProps} aria-label={`${label} from`} value={draft.from} onChange={(e) => update({ from: e.target.value })} />
        <input {...dateProps} aria-label={`${label} to`} value={draft.to} onChange={(e) => update({ to: e.target.value })} />
      </div>
    </Field>
  )
}

/** Renders the control for a column's `meta.filter`. Unknown types render nothing. */
export function DataTableFilterControl(props: FilterControlProps) {
  switch (props.config.type) {
    case 'text':
      return <TextFilter {...props} config={props.config} />
    case 'select':
      return <SelectFilter {...props} />
    case 'number':
      return <NumberFilter {...props} />
    case 'dateRange':
      return <DateRangeFilter {...props} />
    default:
      if (import.meta.env.DEV) {
        console.warn(`DataTable: unsupported filter type "${(props.config as { type: string }).type}" for "${props.label}"`)
      }
      return null
  }
}
