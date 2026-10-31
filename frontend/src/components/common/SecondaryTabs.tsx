import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

export interface SecondaryTab {
  id: string
  label: string
  /** Small text after the label, e.g. a count or "Read only". */
  badge?: ReactNode
  disabled?: boolean
  /** Panel content. Only the active tab's content is rendered. */
  content: ReactNode
}

interface SecondaryTabsProps {
  tabs: SecondaryTab[]
  /** Accessible name of the tab list. */
  label: string
  /** Controlled active tab id (e.g. from the URL). */
  value?: string
  /** Starting tab when not controlled. Default: the first enabled tab. */
  defaultValue?: string
  onChange?: (id: string) => void
  className?: string
}

/**
 * Second-level tabs inside a page (under the page title). Follows the WAI-ARIA
 * tabs pattern: arrow keys / Home / End move between tabs, and only the active
 * panel is rendered, so each tab loads its data when first opened.
 */
export function SecondaryTabs({ tabs, label, value, defaultValue, onChange, className }: SecondaryTabsProps) {
  const baseId = useId()
  const enabled = tabs.filter((tab) => !tab.disabled)
  const [internal, setInternal] = useState(defaultValue ?? enabled[0]?.id)
  const requested = value ?? internal
  // An unknown id (e.g. a stale URL) falls back to the first enabled tab.
  const active = enabled.find((tab) => tab.id === requested) ?? enabled[0]
  const tabRefs = useRef(new Map<string, HTMLButtonElement>())

  const select = (id: string) => {
    if (value === undefined) setInternal(id)
    if (id !== active?.id) onChange?.(id)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const index = enabled.findIndex((tab) => tab.id === active?.id)
    let next: SecondaryTab | undefined
    if (event.key === 'ArrowRight') next = enabled[(index + 1) % enabled.length]
    else if (event.key === 'ArrowLeft') next = enabled[(index - 1 + enabled.length) % enabled.length]
    else if (event.key === 'Home') next = enabled[0]
    else if (event.key === 'End') next = enabled[enabled.length - 1]
    if (!next) return
    event.preventDefault()
    select(next.id)
    tabRefs.current.get(next.id)?.focus()
  }

  return (
    <div className={cn('space-y-4', className)}>
      <div className="-mx-1 overflow-x-auto px-1">
        <div role="tablist" aria-label={label} className="flex min-w-max gap-1 border-b border-slate-200">
          {tabs.map((tab) => {
            const selected = tab.id === active?.id
            return (
              <button
                key={tab.id}
                ref={(element) => {
                  if (element) tabRefs.current.set(tab.id, element)
                  else tabRefs.current.delete(tab.id)
                }}
                type="button"
                role="tab"
                id={`${baseId}-tab-${tab.id}`}
                aria-selected={selected}
                // Only the active panel exists in the DOM.
                aria-controls={selected ? `${baseId}-panel-${tab.id}` : undefined}
                tabIndex={selected ? 0 : -1}
                disabled={tab.disabled}
                onClick={() => select(tab.id)}
                onKeyDown={onKeyDown}
                className={cn(
                  '-mb-px inline-flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors',
                  'focus-visible:rounded-t-md focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-brand-600',
                  'disabled:cursor-not-allowed disabled:opacity-50',
                  selected
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800',
                )}
              >
                {tab.label}
                {/* Keeps "Label Badge" apart in the accessible name; flex layout ignores it. */}
                {tab.badge !== undefined && ' '}
                {tab.badge !== undefined && (
                  <span
                    className={cn(
                      'rounded-full px-2 py-0.5 text-xs font-medium',
                      selected ? 'bg-brand-50 text-brand-700' : 'bg-slate-100 text-slate-600',
                    )}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </div>

      {active && (
        <div
          role="tabpanel"
          id={`${baseId}-panel-${active.id}`}
          aria-labelledby={`${baseId}-tab-${active.id}`}
          // The panel itself is focusable so keyboard users can reach content without controls.
          tabIndex={0}
          className="focus-visible:outline-none"
        >
          {active.content}
        </div>
      )}
    </div>
  )
}
