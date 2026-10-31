import { Navigate, Outlet } from 'react-router'

import { Header } from '@/components/layout/Header'
import { Sidebar } from '@/components/layout/Sidebar'
import { tokenStorage } from '@/services/storage/tokenStorage'

/** App shell for signed-in users: sidebar, header and the current page. */
export function MainLayout() {
  if (!tokenStorage.hasSession()) return <Navigate to="/signin" replace />

  return (
    <div className="flex min-h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="flex-1 p-4 sm:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
