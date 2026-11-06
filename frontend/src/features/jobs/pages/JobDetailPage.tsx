import { Link, useParams, useSearchParams } from 'react-router'

import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { currentStepLabel, formatUtc } from '@/features/authorisation/status'
import { JobApplicationsTab } from '@/features/candidates/components/JobApplicationsTab'
import { CriteriaTab } from '@/features/jobs/components/CriteriaTab'
import { HistoryTab } from '@/features/jobs/components/HistoryTab'
import { JdTab } from '@/features/jobs/components/JdTab'
import { JobActions } from '@/features/jobs/components/JobActions'
import { JobForm } from '@/features/jobs/components/JobForm'
import { QuestionsTab } from '@/features/jobs/components/QuestionsTab'
import { ResumeCriteriaTab } from '@/features/jobs/components/ResumeCriteriaTab'
import { VersionsTab } from '@/features/jobs/components/VersionsTab'
import { useJob, useJobHistory, useUpdateJob } from '@/features/jobs/hooks'
import { changedFields, jobToForm } from '@/features/jobs/job-form'
import { JOB_STATUS_VARIANT, jobStatusLabel } from '@/features/jobs/status'
import { friendlyError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'
import type { Job, JobHistoryEntry } from '@/services/api/jobs'

function BackLink() {
  return (
    <Link to="/jobs" className="text-sm font-medium text-brand-700 hover:underline">
      ← Back to jobs
    </Link>
  )
}

/** What's happening with the job's approval, and what to do next. */
function StatusBanner({ job, latest }: { job: Job; latest: JobHistoryEntry | undefined }) {
  if (job.status.code === 'PENDING_APPROVAL' && latest) {
    const step = currentStepLabel(latest.request)
    return (
      <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        Waiting for approval{step ? `: step ${step}` : ''}.{' '}
        <Link to={`/approvals/${latest.request.id}`} className="font-medium underline">
          Open the request
        </Link>
      </p>
    )
  }
  if (job.status.code === 'DRAFT' && latest && latest.outcome !== 'PENDING') {
    const decider = latest.request.steps.find((step) => step.status === 'REJECTED')?.decided_by_name
    const what = latest.outcome === 'REJECTED' ? `Rejected${decider ? ` by ${decider}` : ''}` : 'Approval was withdrawn'
    return (
      <p role="status" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
        {what}
        {latest.outcome_comment ? `: “${latest.outcome_comment}”` : ''}. Make the changes, then send it again.
      </p>
    )
  }
  if (job.status.code === 'APPROVED') {
    return (
      <p role="status" className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
        Approved. Publish it when you're ready.
      </p>
    )
  }
  return null
}

function DetailsTab({ job }: { job: Job }) {
  const update = useUpdateJob()
  const initial = jobToForm(job)
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      {!job.is_editable && (
        <p className="mb-5 text-sm text-slate-500">
          {job.allowed_actions.includes('create_new_version')
            ? 'Approved jobs can’t be edited. Use “Create new version” to change it.'
            : 'This job can’t be edited in its current status.'}
        </p>
      )}
      <JobForm
        // Fresh form for another job or when editing opens/closes; a save keeps it (and the "saved" note).
        key={`${job.id}-${job.is_editable}`}
        initial={initial}
        readOnly={!job.is_editable}
        submitLabel="Save changes"
        savedMessage="Changes saved."
        onSubmit={async (values) => {
          const changes = changedFields(initial, values)
          if (Object.keys(changes).length > 0) await update.mutateAsync({ id: job.id, changes })
        }}
      />
    </section>
  )
}

export function JobDetailPage() {
  const jobId = Number(useParams().jobId)
  const query = useJob(jobId)
  const history = useJobHistory(jobId, query.data?.status.code)
  const [searchParams, setSearchParams] = useSearchParams()

  if (!Number.isInteger(jobId) || jobId <= 0) return <PageMessage text="This job doesn't exist." />
  if (query.isPending) {
    return (
      <div className="flex items-center gap-2 text-slate-500">
        <Spinner /> Loading the job…
      </div>
    )
  }
  if (query.isError) {
    const notFound = query.error instanceof ApiError && query.error.status === 404
    return <PageMessage text={notFound ? "This job doesn't exist." : friendlyError(query.error, 'view jobs')} />
  }

  const job = query.data
  const latest = history.data?.[history.data.length - 1]
  const tabs: SecondaryTab[] = [
    { id: 'details', label: 'Details', content: <DetailsTab job={job} /> },
    {
      id: 'criteria',
      label: 'Selection criteria',
      badge: job.selection_criteria.length || undefined,
      content: <CriteriaTab job={job} />,
    },
    {
      id: 'resume',
      label: 'Resume criteria',
      badge: job.resume_criteria.length
        ? `${job.resume_criteria.filter((row) => row.is_set).length}/${job.resume_criteria.length}`
        : undefined,
      content: <ResumeCriteriaTab job={job} />,
    },
    { id: 'questions', label: 'Questions', content: <QuestionsTab job={job} /> },
    { id: 'jd', label: 'Job description', badge: job.jd_filename ? '✓' : undefined, content: <JdTab job={job} /> },
    {
      id: 'history',
      label: 'Approval history',
      badge: history.data?.length || undefined,
      content: <HistoryTab entries={history.data} isPending={history.isPending} error={history.error} />,
    },
    { id: 'applications', label: 'Applications', content: <JobApplicationsTab job={job} /> },
    { id: 'versions', label: 'Versions', badge: job.version > 1 ? job.version : undefined, content: <VersionsTab job={job} /> },
  ]

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <BackLink />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold text-slate-900">{job.title}</h1>
            <DataTableBadge variant={JOB_STATUS_VARIANT[job.status.code]}>{jobStatusLabel(job.status.code)}</DataTableBadge>
          </div>
          <p className="text-sm text-slate-500">
            <span className="font-mono">{job.job_code}</span> · v{job.version} · created by {job.created_by} on{' '}
            {formatUtc(job.created_at)}
            {job.modified_at && ` · updated ${formatUtc(job.modified_at)}`}
          </p>
        </div>
        {/* Reset (and drop an old error) whenever the job changes. */}
        <JobActions key={`${job.id}-${job.status.code}-${job.modified_at ?? ''}`} job={job} />
      </div>

      <StatusBanner job={job} latest={latest} />

      <SecondaryTabs
        label="Job sections"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'details'}
        onChange={(id) => setSearchParams(id === 'details' ? {} : { tab: id }, { replace: true })}
      />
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
