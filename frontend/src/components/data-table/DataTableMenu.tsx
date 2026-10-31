import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { cn } from '@/lib/utils'

const MENU_MAX_WIDTH = 256
const VIEWPORT_MARGIN = 8
/** Below this much room under the trigger, the menu opens upwards. */
const MIN_SPACE_BELOW = 220

export interface DataTableMenuItem {
  id: string
  label: ReactNode
  icon?: ReactNode
  /** Hover hint (e.g. why the item is disabled). */
  title?: string
  disabled?: boolean
  danger?: boolean
  /** Runs after the menu closes. Receives the trigger, for returning focus. */
  onSelect: (trigger: HTMLElement | null) => void
}

interface MenuPosition {
  placement: 'below' | 'above'
  style: CSSProperties
}

function menuPosition(trigger: HTMLElement): MenuPosition {
  const rect = trigger.getBoundingClientRect()
  // The menu's right edge lines up with the trigger, clamped to the viewport.
  const right = Math.min(
    Math.max(rect.right, Math.min(MENU_MAX_WIDTH, window.innerWidth - VIEWPORT_MARGIN * 2) + VIEWPORT_MARGIN),
    window.innerWidth - VIEWPORT_MARGIN,
  )
  const placement = window.innerHeight - rect.bottom >= MIN_SPACE_BELOW ? 'below' : 'above'
  return { placement, style: { left: right, top: placement === 'below' ? rect.bottom : rect.top } }
}

/**
 * A button that opens a menu: arrow keys, Home/End, Escape and Tab; closes on
 * outside click, scroll and resize; focus returns to the button. The menu is
 * portaled into `portalContainer` (the table root) so it inherits the theme.
 */
export function DataTableMenu({
  items,
  portalContainer,
  triggerContent,
  triggerLabel,
  triggerClassName,
}: {
  items: DataTableMenuItem[]
  portalContainer: HTMLElement | null
  triggerContent: ReactNode
  /** Accessible name when the trigger has no text (e.g. an icon). */
  triggerLabel?: string
  triggerClassName?: string
}) {
  const menuId = useId()
  const triggerId = useId()
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const itemRefs = useRef<(HTMLButtonElement | null)[]>([])
  const [position, setPosition] = useState<MenuPosition | null>(null)
  const [activeIndex, setActiveIndex] = useState(0)
  const isOpen = position !== null

  const openMenu = (focus: 'first' | 'last') => {
    if (!triggerRef.current) return
    setActiveIndex(focus === 'first' ? 0 : items.length - 1)
    setPosition(menuPosition(triggerRef.current))
  }
  const closeMenu = (returnFocus: boolean) => {
    setPosition(null)
    if (returnFocus) triggerRef.current?.focus()
  }

  // Move focus to the active item while open.
  useEffect(() => {
    if (isOpen) itemRefs.current[activeIndex]?.focus()
  }, [isOpen, activeIndex])

  // Close on outside pointer down, scroll and resize.
  useEffect(() => {
    if (!isOpen) return
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node
      if (!menuRef.current?.contains(target) && !triggerRef.current?.contains(target)) setPosition(null)
    }
    const dismiss = () => setPosition(null)
    document.addEventListener('pointerdown', onPointerDown)
    window.addEventListener('scroll', dismiss, true)
    window.addEventListener('resize', dismiss)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      window.removeEventListener('scroll', dismiss, true)
      window.removeEventListener('resize', dismiss)
    }
  }, [isOpen])

  if (items.length === 0) return null

  const select = (item: DataTableMenuItem) => {
    if (item.disabled) return
    closeMenu(false)
    item.onSelect(triggerRef.current)
  }

  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    event.stopPropagation()
    const last = items.length - 1
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault()
        setActiveIndex((index) => (index >= last ? 0 : index + 1))
        break
      case 'ArrowUp':
        event.preventDefault()
        setActiveIndex((index) => (index <= 0 ? last : index - 1))
        break
      case 'Home':
        event.preventDefault()
        setActiveIndex(0)
        break
      case 'End':
        event.preventDefault()
        setActiveIndex(last)
        break
      case 'Escape':
      case 'Tab':
        event.preventDefault()
        closeMenu(true)
        break
    }
  }

  return (
    <>
      <button
        ref={triggerRef}
        id={triggerId}
        type="button"
        className={triggerClassName}
        aria-label={triggerLabel}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-controls={isOpen ? menuId : undefined}
        onClick={() => (isOpen ? closeMenu(false) : openMenu('first'))}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            openMenu(event.key === 'ArrowDown' ? 'first' : 'last')
          }
        }}
      >
        {triggerContent}
      </button>
      {position &&
        createPortal(
          <div
            ref={menuRef}
            id={menuId}
            role="menu"
            aria-labelledby={triggerId}
            className="data-table__menu"
            data-placement={position.placement}
            style={position.style}
            onKeyDown={onMenuKeyDown}
            // React events bubble through portals; keep them away from the row.
            onClick={(event) => event.stopPropagation()}
          >
            {items.map((item, index) => (
              <button
                key={item.id}
                ref={(element) => {
                  itemRefs.current[index] = element
                }}
                type="button"
                role="menuitem"
                tabIndex={index === activeIndex ? 0 : -1}
                aria-disabled={item.disabled || undefined}
                title={item.title}
                className={cn('data-table__menu-item', item.danger && 'data-table__menu-item--danger')}
                onClick={() => select(item)}
                onMouseEnter={() => setActiveIndex(index)}
              >
                {item.icon && (
                  <span className="data-table__menu-icon" aria-hidden="true">
                    {item.icon}
                  </span>
                )}
                {item.label}
              </button>
            ))}
          </div>,
          portalContainer ?? document.body,
        )}
    </>
  )
}
