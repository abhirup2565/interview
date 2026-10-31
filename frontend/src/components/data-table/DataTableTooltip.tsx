import { useCallback, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

const OPEN_DELAY_MS = 300
const CLOSE_DELAY_MS = 120
const VIEWPORT_MARGIN = 8
const MAX_WIDTH = 320
/** Below this much room above the trigger, the tooltip opens underneath instead. */
const MIN_SPACE_ABOVE = 140

const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'

// The tooltip is portaled to <body>, outside any [data-theme] wrapper, so its
// theme variables are copied from the trigger when it opens.
const THEME_VARIABLES = [
  '--data-table-tooltip-bg',
  '--data-table-tooltip-text',
  '--data-table-tooltip-border',
  '--data-table-tooltip-shadow',
]

interface Position {
  placement: 'top' | 'bottom'
  style: CSSProperties
}

function computePosition(trigger: HTMLElement): Position {
  const rect = trigger.getBoundingClientRect()
  const computed = getComputedStyle(trigger)
  const theme: Record<string, string> = {}
  for (const name of THEME_VARIABLES) theme[name] = computed.getPropertyValue(name)

  // Center on the trigger, but keep a full-width tooltip inside the viewport.
  const maxWidth = Math.min(MAX_WIDTH, window.innerWidth - VIEWPORT_MARGIN * 2)
  const half = maxWidth / 2
  const center = Math.min(
    Math.max(rect.left + rect.width / 2, VIEWPORT_MARGIN + half),
    window.innerWidth - VIEWPORT_MARGIN - half,
  )
  const placement = rect.top >= MIN_SPACE_ABOVE ? 'top' : 'bottom'

  return {
    placement,
    style: {
      ...theme,
      left: center,
      top: placement === 'top' ? rect.top : rect.bottom,
      maxWidth,
    },
  }
}

/**
 * Accessible tooltip: opens on hover (after a short delay) and on keyboard
 * focus, closes on Escape, blur, mouse leave, scroll and resize. Plain text
 * triggers get a tab stop; triggers that already contain a focusable element
 * (a link or button) don't get an extra one. Clicks pass through untouched.
 */
export function DataTableTooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  const tooltipId = useId()
  const triggerRef = useRef<HTMLSpanElement | null>(null)
  const timerRef = useRef<number | undefined>(undefined)
  const [position, setPosition] = useState<Position | null>(null)
  const [needsTabStop, setNeedsTabStop] = useState(true)

  const setTrigger = useCallback((node: HTMLSpanElement | null) => {
    triggerRef.current = node
    if (node) setNeedsTabStop(node.querySelector(FOCUSABLE) === null)
  }, [])

  const clearTimer = useCallback(() => window.clearTimeout(timerRef.current), [])

  const open = useCallback(
    (delay: number) => {
      clearTimer()
      const show = () => {
        if (triggerRef.current) setPosition(computePosition(triggerRef.current))
      }
      if (delay === 0) show()
      else timerRef.current = window.setTimeout(show, delay)
    },
    [clearTimer],
  )

  const close = useCallback(
    (delay: number) => {
      clearTimer()
      if (delay === 0) setPosition(null)
      else timerRef.current = window.setTimeout(() => setPosition(null), delay)
    },
    [clearTimer],
  )

  const isOpen = position !== null

  useEffect(() => clearTimer, [clearTimer])

  useEffect(() => {
    if (!isOpen) return
    const dismiss = () => close(0)
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') dismiss()
    }
    window.addEventListener('scroll', dismiss, true)
    window.addEventListener('resize', dismiss)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('scroll', dismiss, true)
      window.removeEventListener('resize', dismiss)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [isOpen, close])

  return (
    <>
      <span
        ref={setTrigger}
        className="data-table-tooltip__trigger"
        tabIndex={needsTabStop ? 0 : undefined}
        aria-describedby={isOpen ? tooltipId : undefined}
        onMouseEnter={() => open(OPEN_DELAY_MS)}
        onMouseLeave={() => close(CLOSE_DELAY_MS)}
        onFocus={() => open(0)}
        onBlur={() => close(0)}
      >
        {children}
      </span>
      {position &&
        createPortal(
          <div
            id={tooltipId}
            role="tooltip"
            className="data-table-tooltip"
            data-placement={position.placement}
            style={position.style}
            // Moving the pointer onto the tooltip keeps it open (so it can be read or selected).
            onMouseEnter={clearTimer}
            onMouseLeave={() => close(CLOSE_DELAY_MS)}
          >
            {content}
          </div>,
          document.body,
        )}
    </>
  )
}
