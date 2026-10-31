import { motion } from 'motion/react'

import { Spinner } from '@/components/common/Spinner'
import { useCurrentUser } from '@/features/auth/hooks'
import { fadeInUp } from '@/lib/motion'

export function DashboardPage() {
  const { data: user, isPending, isError, error } = useCurrentUser()

  if (isPending) {
    return (
      <div className="flex items-center gap-2 text-slate-500">
        <Spinner /> Loading your account…
      </div>
    )
  }

  if (isError) {
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Could not load your account: {error.message}
      </div>
    )
  }

  return (
    <motion.div {...fadeInUp} className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Welcome, {user.name}</h1>
        <p className="mt-1 text-slate-500">Here is an overview of your account.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-medium text-slate-500">Employee ID</h2>
          <p className="mt-1 text-lg font-semibold text-slate-900">{user.employee_id}</p>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-medium text-slate-500">Roles</h2>
          {user.roles.length > 0 ? (
            <ul className="mt-2 flex flex-wrap gap-2">
              {user.roles.map((role) => (
                <li key={role.id} className="rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700">
                  {role.role}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-slate-600">No roles assigned yet.</p>
          )}
        </section>
      </div>
    </motion.div>
  )
}
