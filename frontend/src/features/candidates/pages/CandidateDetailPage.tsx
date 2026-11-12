import { Link, useParams } from 'react-router'

import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import { CvButton } from '@/features/candidates/components/CvButton'
import { useCandidate } from '@/features/candidates/hooks'
import { APPLICATION_STATUS_VARIANT } from '@/features/candidates/status'
import { friendlyError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'

function BackLink() {
  return (
    <Link to="/candidates" className="text-sm font-medium text-brand-700 hover:underline">
      ← Back to candidates
    </Link>
  )
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium tracking-wide text-slate-500 uppercase">{label}</dt>
      <dd className="mt-1 text-sm text-slate-900">{children}</dd>
    </div>
  )
}

export function CandidateDetailPage() {
  const candidateId = Number(useParams().candidateId)
  const query = useCandidate(candidateId)

  if (!Number.isInteger(candidateId) || candidateId <= 0) return <PageMessage text="This candidate doesn't exist." />
  if (query.isPending) {
    return (
      <div className="flex items-center gap-2 text-slate-500">
        <Spinner /> Loading the candidate…
      </div>
    )
  }
  if (query.isError) {
    const notFound = query.error instanceof ApiError && query.error.status === 404
    return <PageMessage text={notFound ? "This candidate doesn't exist." : friendlyError(query.error, 'view candidates')} />
  }

  const candidate = query.data
  const applications = [...candidate.applications].sort((a, b) => b.received_at.localeCompare(a.received_at))

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <BackLink />
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold text-slate-900">
          {candidate.first_name} {candidate.last_name}
        </h1>
        <p className="text-sm text-slate-500">
          Applied by email · first mail {formatUtc(candidate.created_at)}
          {candidate.modified_at && ` · details updated ${formatUtc(candidate.modified_at)}`}
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <dl className="grid gap-5 sm:grid-cols-3">
          <Detail label="Email">
            <a href={`mailto:${candidate.email}`} className="text-brand-700 hover:underline">
              {candidate.email}
            </a>
          </Detail>
          <Detail label="Phone">{candidate.phone}</Detail>
          <Detail label="Applications">{candidate.applications.length}</Detail>
        </dl>
        <p className="mt-5 text-xs text-slate-500">
          Name and phone come from the candidate's latest mail.
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Applications</h2>
        <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
          {applications.map((application) => (
            <li key={application.id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to={`/jobs/${application.job_id}?tab=applications`} className="font-medium text-slate-900 hover:underline">
                    {application.job_title}
                  </Link>
                  <span className="font-mono text-xs text-slate-500">{application.job_code}</span>
                  <DataTableBadge variant={APPLICATION_STATUS_VARIANT[application.status]}>{application.status_name}</DataTableBadge>
                </div>
                <p className="text-sm text-slate-500">Received {formatUtc(application.received_at)}</p>
              </div>
              <div className="flex items-center gap-3">
                <Link to={`/applications/${application.id}/screening`} className="text-sm font-medium text-brand-700 hover:underline">
                  CV screening
                </Link>
                <CvButton applicationId={application.id} filename={application.cv_filename} />
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function PageMessage({ text }: { text: string }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <BackLink />
      <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
        {text}
      </div>
    </div>
  )
}
