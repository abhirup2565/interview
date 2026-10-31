import { createBrowserRouter } from 'react-router'

import { AuthLayout } from '@/app/layouts/AuthLayout'
import { MainLayout } from '@/app/layouts/MainLayout'
import { NotFound } from '@/components/common/NotFound'
import { SignInPage } from '@/features/auth/pages/SignInPage'
import { DashboardPage } from '@/features/dashboard/pages/DashboardPage'
import { RoleAssignmentPage } from '@/features/role-access/pages/RoleAssignmentPage'
import { UsersPage } from '@/features/users/pages/UsersPage'

export const router = createBrowserRouter([
  {
    // Pages for signed-out users.
    element: <AuthLayout />,
    children: [{ path: '/signin', element: <SignInPage /> }],
  },
  {
    // Everything else needs a signed-in user.
    element: <MainLayout />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: '/users', element: <UsersPage /> },
      { path: '/role-assignment', element: <RoleAssignmentPage /> },
    ],
  },
  // Development-only component demo. Not included in production builds.
  ...(import.meta.env.DEV
    ? [
        {
          path: '/dev/data-table',
          lazy: async () => ({
            Component: (await import('@/features/data-table-demo/DataTableDemo')).DataTableDemo,
          }),
        },
      ]
    : []),
  { path: '*', element: <NotFound /> },
])
