import { Link, useParams } from 'react-router'

import { Button } from '@/components/common/Button'
import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import { CvButton } from '@/features/candidates/components/CvButton'
import { useApplication, useApplicationScreening, useRerunScreening } from '@/features/screening/hooks'
import {
  expectedText,
  formatPoints,
  OUTCOME_LABELS,
  OUTCOME_VARIANT,
  SCREENING_STATUS_LABELS,
  SCREENING_STATUS_VARIANT,
  SUGGESTION_LABELS,
  SUGGESTION_VARIANT,
} from '@/features/screening/status'
import { friendlyError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'
import type { Application } from '@/services/api/candidates'
import type { ScreeningDetail, ScreeningResult } from '@/services/api/screenings'

/** One application's CV screening: the score, and for every resume criterion what the CV showed and why. */
export function ApplicationScreeningPage() {
  const applicationId = Number(useParams().applicationId)
  const application = useApplication(applicationId)
  const screening = useApplicationScreening(applicationId)

  if (!Number.isInteger(applicationId) || applicationId <= 0) return <PageMessage text="This application doesn't exist." />
  if (application.isPending) {
    return (
      <div className="flex items-center gap-2 text-slate-500">
        <Spinner /> Loading the application…
      </div>
    )
  }
  if (application.isError) {
    const notFound = application.error instanceof ApiError && application.error.status === 404
    return <PageMessage text={notFound ? "This application doesn't exist." : friendlyError(application.error, 'view applications')} />
  }

  const app = application.data
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link to={`/jobs/${app.job_id}?tab=applications`} className="text-sm font-medium text-brand-700 hover:underline">
        ← Back to the job's applications
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold text-slate-900">
            CV screening:{' '}
            <Link to={`/candidates/${app.candidate.id}`} className="hover:underline">
              {app.candidate.first_name} {app.candidate.last_name}
            </Link>
          </h1>
          <p className="text-sm text-slate-500">
            {app.job_title} <span className="font-mono">{app.job_code}</span> v{app.job_version} · received{' '}
            {formatUtc(app.received_at)} ·{' '}
            <Link to={`/applications/${app.id}/call`} className="text-brand-700 hover:underline">
              Screening call
            </Link>
          </p>
        </div>
        <CvButton applicationId={app.id} filename={app.cv_filename} />
      </div>

      {screening.isPending ? (
        <div className="flex items-center gap-2 text-slate-500">
          <Spinner /> Loading the screening…
        </div>
      ) : screening.isError ? (
        <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
          {friendlyError(screening.error, 'view CV screenings')}
        </div>
      ) : screening.data === null ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          This CV hasn't been queued for screening yet. New applications are screened a few seconds after they arrive.
        </div>
      ) : (
        <>
          <Summary screening={screening.data} application={app} />
          {screening.data.results.length > 0 && <Criteria results={screening.data.results} />}
        </>
      )}
    </div>
  )
}

function Summary({ screening, application }: { screening: ScreeningDetail; application: Application }) {
  const rerun = useRerunScreening(application.id)
  const waiting = screening.status === 'PENDING'

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            {screening.score !== null && (
              <p className="text-3xl font-semibold text-slate-900 tabular-nums">
                {formatPoints(screening.score)}
                <span className="text-base font-normal text-slate-500"> / 100</span>
              </p>
            )}
            {screening.suggestion && (
              <DataTableBadge variant={SUGGESTION_VARIANT[screening.suggestion]}>
                {SUGGESTION_LABELS[screening.suggestion]}
              </DataTableBadge>
            )}
            {(screening.status !== 'DONE' || screening.score === null) && (
              <DataTableBadge variant={SCREENING_STATUS_VARIANT[screening.status]}>
                {SCREENING_STATUS_LABELS[screening.status]}
              </DataTableBadge>
            )}
          </div>
          <p className="text-sm text-slate-600">
            {screening.pass_mark !== null
              ? `The job's pass mark is ${screening.pass_mark}.`
              : screening.status === 'DONE'
                ? 'This job version has no pass mark, so there is a score but no suggestion.'
                : null}
          </p>
          {waiting && (
            <p className="flex items-center gap-2 text-sm text-slate-600">
              <Spinner />
              {screening.attempts > 0
                ? `Trying again after an error (${screening.attempts} so far)${screening.next_attempt_at ? `, next at ${formatUtc(screening.next_attempt_at)}` : ''}.`
                : 'Reading the CV…'}
            </p>
          )}
          {screening.reason && !waiting && <p className="text-sm text-slate-700">{screening.reason}</p>}
          {screening.completed_at && !waiting && (
            <p className="text-xs text-slate-500">
              Screened {formatUtc(screening.completed_at)}
              {screening.model && ` · read by ${screening.model}`}
            </p>
          )}
        </div>
        <div className="flex flex-col items-end gap-1">
          <Button variant="secondary" onClick={() => rerun.mutate(screening.id)} isLoading={rerun.isPending} disabled={waiting}>
            Screen again
          </Button>
          {rerun.isError && (
            <span role="alert" className="max-w-64 text-right text-xs text-red-600">
              {friendlyError(rerun.error, 're-run CV screenings')}
            </span>
          )}
        </div>
      </div>
      <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        AI suggestion — a person decides.
        {screening.results.length > 0 &&
          " The candidate's name, email and phone were removed before the AI read the CV, and every quote below was" +
            ' checked against the CV’s text: a criterion without one counts as not found.'}
      </p>
    </section>
  )
}

function Criteria({ results }: { results: ScreeningResult[] }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-slate-900">Resume criteria</h2>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <caption className="sr-only">How the CV did on each resume criterion</caption>
          <thead className="bg-slate-50 text-left text-xs font-medium tracking-wide text-slate-500 uppercase">
            <tr>
              <th scope="col" className="px-4 py-3">Criterion</th>
              <th scope="col" className="px-4 py-3">Expected</th>
              <th scope="col" className="px-4 py-3">In the CV</th>
              <th scope="col" className="px-4 py-3">Result</th>
              <th scope="col" className="px-4 py-3 text-right">Points</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 align-top">
            {results.map((result) => (
              <tr key={result.resume_criteria_id}>
                <td className="px-4 py-3">
                  <p className="font-medium text-slate-900">{result.question}</p>
                  <p className="text-xs text-slate-500">{result.category}</p>
                </td>
                <td className="px-4 py-3 text-slate-700">{expectedText(result)}</td>
                <td className="max-w-md px-4 py-3">
                  {result.found ? <p className="text-slate-900">{result.found}</p> : <p className="text-slate-400">—</p>}
                  {result.evidence && (
                    <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 text-xs text-slate-600 italic">
                      “{result.evidence}”
                    </blockquote>
                  )}
                </td>
                <td className="px-4 py-3">
                  <DataTableBadge variant={OUTCOME_VARIANT[result.outcome]}>{OUTCOME_LABELS[result.outcome]}</DataTableBadge>
                  {result.note && <p className="mt-1 text-xs text-slate-500">{result.note}</p>}
                </td>
                <td className="px-4 py-3 text-right whitespace-nowrap tabular-nums">
                  {result.weightage === null ? (
                    <span className="text-slate-400">—</span>
                  ) : (
                    <>
                      <span className="font-medium text-slate-900">{formatPoints(result.points)}</span>
                      <span className="text-slate-500"> / {result.weightage}</span>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function PageMessage({ text }: { text: string }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link to="/candidates" className="text-sm font-medium text-brand-700 hover:underline">
        ← Back to candidates
      </Link>
      <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
        {text}
      </div>
    </div>
  )
}
