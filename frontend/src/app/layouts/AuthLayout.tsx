import { motion } from 'motion/react'
import { Navigate, Outlet } from 'react-router'

import { Logo } from '@/components/brand/Logo'
import { fadeInUp } from '@/lib/motion'
import { tokenStorage } from '@/services/storage/tokenStorage'

/** Centered card layout for sign-in. Signed-in users are sent to the app. */
export function AuthLayout() {
  if (tokenStorage.hasSession()) return <Navigate to="/" replace />

  return (
    <div className="flex min-h-full items-center justify-center bg-gradient-to-br from-brand-50 via-white to-slate-100 px-4 py-12">
      <motion.div {...fadeInUp} className="w-full max-w-sm">
        <div className="mb-8 flex justify-center">
          <Logo />
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <Outlet />
        </div>
      </motion.div>
    </div>
  )
}
