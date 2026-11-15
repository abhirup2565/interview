import { createBrowserRouter } from 'react-router'

import { AuthLayout } from '@/app/layouts/AuthLayout'
import { MainLayout } from '@/app/layouts/MainLayout'
import { NotFound } from '@/components/common/NotFound'
import { SignInPage } from '@/features/auth/pages/SignInPage'
import { ApprovalSetupPage } from '@/features/authorisation/pages/ApprovalSetupPage'
import { ApprovalsPage } from '@/features/authorisation/pages/ApprovalsPage'
import { RequestDetailPage } from '@/features/authorisation/pages/RequestDetailPage'
import { ApplicationCallPage } from '@/features/calls/pages/ApplicationCallPage'
import { CandidateDetailPage } from '@/features/candidates/pages/CandidateDetailPage'
import { CandidatesPage } from '@/features/candidates/pages/CandidatesPage'
import { InboundEmailsPage } from '@/features/candidates/pages/InboundEmailsPage'
import { DashboardPage } from '@/features/dashboard/pages/DashboardPage'
import { JobDetailPage } from '@/features/jobs/pages/JobDetailPage'
import { JobsPage } from '@/features/jobs/pages/JobsPage'
import { NewJobPage } from '@/features/jobs/pages/NewJobPage'
import { QuestionBankPage } from '@/features/question-bank/pages/QuestionBankPage'
import { ResumeCriteriaPage } from '@/features/resume-criteria/pages/ResumeCriteriaPage'
import { ApplicationScreeningPage } from '@/features/screening/pages/ApplicationScreeningPage'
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
      { path: '/approvals', element: <ApprovalsPage /> },
      { path: '/approvals/:requestId', element: <RequestDetailPage /> },
      { path: '/approval-setup', element: <ApprovalSetupPage /> },
      { path: '/jobs', element: <JobsPage /> },
      { path: '/jobs/new', element: <NewJobPage /> },
      { path: '/jobs/:jobId', element: <JobDetailPage /> },
      { path: '/candidates', element: <CandidatesPage /> },
      { path: '/candidates/:candidateId', element: <CandidateDetailPage /> },
      { path: '/applications/:applicationId/screening', element: <ApplicationScreeningPage /> },
      { path: '/applications/:applicationId/call', element: <ApplicationCallPage /> },
      { path: '/incoming-mails', element: <InboundEmailsPage /> },
      { path: '/question-bank', element: <QuestionBankPage /> },
      { path: '/resume-criteria', element: <ResumeCriteriaPage /> },
    ],
  },
  {
    // Public: a candidate's screening call, from the emailed link (the token is the key).
    path: '/call/:token',
    lazy: async () => ({
      Component: (await import('@/features/calls/pages/CandidateCallPage')).CandidateCallPage,
    }),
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
