import type { ReactNode } from 'react'
import { NavLink } from 'react-router'

import { Logo } from '@/components/brand/Logo'
import { useInbox } from '@/features/authorisation/hooks'
import { cn } from '@/lib/utils'

const iconProps = {
  viewBox: '0 0 20 20',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  width: 18,
  height: 18,
  'aria-hidden': true,
} as const

const icons = {
  dashboard: (
    <svg {...iconProps}>
      <rect x="3" y="3" width="6" height="6" rx="1.5" />
      <rect x="11" y="3" width="6" height="6" rx="1.5" />
      <rect x="3" y="11" width="6" height="6" rx="1.5" />
      <rect x="11" y="11" width="6" height="6" rx="1.5" />
    </svg>
  ),
  users: (
    <svg {...iconProps} strokeLinecap="round">
      <circle cx="8" cy="7" r="3" />
      <path d="M2.5 16.5c.6-2.8 2.8-4.5 5.5-4.5s4.9 1.7 5.5 4.5M13.5 4.5a2.8 2.8 0 0 1 0 5.2M15.5 12.4c1 .7 1.7 2 2 3.6" />
    </svg>
  ),
  roles: (
    <svg {...iconProps} strokeLinejoin="round">
      <path d="M10 2.5 16 5v4.5c0 3.7-2.5 6.6-6 8-3.5-1.4-6-4.3-6-8V5Z" />
      <path d="m7.5 10 1.8 1.8 3.2-3.6" strokeLinecap="round" />
    </svg>
  ),
  approvals: (
    <svg {...iconProps} strokeLinecap="round" strokeLinejoin="round">
      <rect x="3.5" y="3" width="13" height="14.5" rx="2" />
      <path d="m7 10 2 2 4-4.5M7 14.5h6" />
    </svg>
  ),
  setup: (
    <svg {...iconProps} strokeLinecap="round">
      <path d="M4 5.5h7M15 5.5h1M4 10h2M10 10h6M4 14.5h9M17 14.5h-1" />
      <circle cx="13" cy="5.5" r="1.8" />
      <circle cx="8" cy="10" r="1.8" />
      <circle cx="14.5" cy="14.5" r="1.8" />
    </svg>
  ),
} satisfies Record<string, ReactNode>

const navItems = [
  { to: '/', label: 'Dashboard', icon: icons.dashboard, end: true },
  { to: '/users', label: 'Users', icon: icons.users, end: false },
  { to: '/role-assignment', label: 'Role assignment', icon: icons.roles, end: false },
  { to: '/approvals', label: 'Approvals', icon: icons.approvals, end: false, badge: 'inbox' as const },
  { to: '/approval-setup', label: 'Approval setup', icon: icons.setup, end: false },
]

export function Sidebar() {
  // Requests waiting for the signed-in user (refreshes every minute).
  const waiting = useInbox().data?.length ?? 0
  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
      <div className="flex h-16 items-center px-5">
        <Logo />
      </div>
      <nav className="flex flex-col gap-1 px-3 py-4" aria-label="Main">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
              )
            }
          >
            {item.icon}
            {item.label}
            {'badge' in item && waiting > 0 && (
              <span className="ml-auto rounded-full bg-brand-600 px-2 py-0.5 text-xs font-semibold text-white">
                {waiting}
                <span className="sr-only"> waiting for you</span>
              </span>
            )}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
