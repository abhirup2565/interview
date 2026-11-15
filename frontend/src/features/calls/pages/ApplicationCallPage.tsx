import { Link, useParams } from 'react-router'

import { Button } from '@/components/common/Button'
import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import {
  useCallAnalysis,
  useCallTranscripts,
  useCancelInvitation,
  useInvitations,
  useInvite,
  useRerunCallAnalysis,
} from '@/features/calls/hooks'
import {
  ANALYSIS_STATUS_LABELS,
  ANALYSIS_STATUS_VARIANT,
  canCancel,
  END_REASON_LABELS,
  INVITATION_STATUS_LABELS,
  INVITATION_STATUS_VARIANT,
  isOpen,
  scoreBasis,
} from '@/features/calls/status'
import { useApplication } from '@/features/screening/hooks'
import { expectedText, formatPoints, OUTCOME_LABELS, OUTCOME_VARIANT } from '@/features/screening/status'
import { friendlyError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'
import type { Application } from '@/services/api/candidates'
import type { CallAnalysisDetail, CallAnswer, Invitation } from '@/services/api/screeningCalls'

/**
 * One application's screening call: invite the candidate (an emailed link), follow the invitation,
 * then read the analysis (each criterion and question with the candidate's own words) and the
 * transcript. The analysis is an AI suggestion: a person decides.
 */
export function ApplicationCallPage() {
  const applicationId = Number(useParams().applicationId)
  const application = useApplication(applicationId)
  const invitations = useInvitations(applicationId)

  if (!Number.isInteger(applicationId) || applicationId <= 0) return <PageMessage text="This application doesn't exist." />
  if (application.isPending) return <Loading text="Loading the application…" />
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
            Screening call:{' '}
            <Link to={`/candidates/${app.candidate.id}`} className="hover:underline">
              {app.candidate.first_name} {app.candidate.last_name}
            </Link>
          </h1>
          <p className="text-sm text-slate-500">
            {app.job_title} <span className="font-mono">{app.job_code}</span> v{app.job_version} ·{' '}
            <Link to={`/applications/${app.id}/screening`} className="text-brand-700 hover:underline">
              CV screening
            </Link>
          </p>
        </div>
      </div>

      {invitations.isPending ? (
        <Loading text="Loading the invitations…" />
      ) : invitations.isError ? (
        <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
          {friendlyError(invitations.error, 'view screening calls')}
        </div>
      ) : (
        <CallSections application={app} invitations={invitations.data} />
      )}
    </div>
  )
}

function CallSections({ application, invitations }: { application: Application; invitations: Invitation[] }) {
  const current = invitations[0] // newest first
  const callsOver = current !== undefined && (current.status === 'COMPLETED' || current.status === 'EXPIRED')
  const analysis = useCallAnalysis(application.id, current?.id, callsOver)

  return (
    <>
      <InvitationCard application={application} invitation={current} />
      {current && callsOver && (
        analysis.isPending ? (
          <Loading text="Loading the analysis…" />
        ) : analysis.isError ? (
          <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
            {friendlyError(analysis.error, 'view call analyses')}
          </div>
        ) : analysis.data === null ? (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            The call is over. Its analysis starts a few seconds after the call ends.
          </div>
        ) : (
          <>
            <AnalysisSummary analysis={analysis.data} applicationId={application.id} />
            <Answers answers={analysis.data.answers} />
          </>
        )
      )}
      {current && current.calls.length > 0 && <Transcript invitation={current} candidateName={application.candidate.first_name} />}
    </>
  )
}

function InvitationCard({ application, invitation }: { application: Application; invitation: Invitation | undefined }) {
  const invite = useInvite(application.id)
  const cancel = useCancelInvitation(application.id)
  const open = invitation !== undefined && isOpen(invitation)

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          {invitation === undefined ? (
            <p className="text-sm text-slate-700">
              {application.candidate.first_name} hasn't been invited to a screening call yet.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <DataTableBadge variant={INVITATION_STATUS_VARIANT[invitation.status]}>
                  {INVITATION_STATUS_LABELS[invitation.status]}
                </DataTableBadge>
                <span className="text-sm text-slate-500">
                  Invited {formatUtc(invitation.created_at)} · link valid until {formatUtc(invitation.expires_at)}
                </span>
              </div>
              {invitation.emailed_at && (
                <p className="text-sm text-slate-600">
                  Emailed to {application.candidate.email} at {formatUtc(invitation.emailed_at)}.
                </p>
              )}
              {invitation.email_error && (
                <p className="text-sm text-red-700">The email couldn't be sent: {invitation.email_error}</p>
              )}
            </>
          )}
        </div>
        <div className="flex flex-col items-end gap-1">
          {open ? (
            canCancel(invitation) && (
              <Button variant="secondary" onClick={() => cancel.mutate(invitation.id)} isLoading={cancel.isPending}>
                Cancel invitation
              </Button>
            )
          ) : (
            <Button onClick={() => invite.mutate()} isLoading={invite.isPending}>
              {invitation === undefined ? 'Invite to a screening call' : 'Invite again'}
            </Button>
          )}
          {(invite.isError || cancel.isError) && (
            <span role="alert" className="max-w-64 text-right text-xs text-red-600">
              {friendlyError(invite.error ?? cancel.error, invite.isError ? 'invite candidates to calls' : 'cancel invitations')}
            </span>
          )}
        </div>
      </div>
      <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        The candidate gets an email with a link to talk to an AI interviewer in their browser, any time in the next 7
        days. It asks the job's questions and selection criteria. Only a transcript is kept, no audio.
      </p>
    </section>
  )
}

function AnalysisSummary({ analysis, applicationId }: { analysis: CallAnalysisDetail; applicationId: number }) {
  const rerun = useRerunCallAnalysis(applicationId, analysis.invitation_id)
  const waiting = analysis.status === 'PENDING'

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            {analysis.score !== null && (
              <p className="text-3xl font-semibold text-slate-900 tabular-nums">
                {formatPoints(analysis.score)}
                <span className="text-base font-normal text-slate-500"> / 100</span>
              </p>
            )}
            <DataTableBadge variant={ANALYSIS_STATUS_VARIANT[analysis.status]}>{ANALYSIS_STATUS_LABELS[analysis.status]}</DataTableBadge>
            {!analysis.complete && <DataTableBadge variant="warning">Call not finished</DataTableBadge>}
          </div>
          {analysis.score !== null && <p className="text-sm text-slate-600">{scoreBasis(analysis.answers)}</p>}
          {!analysis.complete && (
            <p className="text-sm text-slate-600">
              The candidate stopped before the end and the link expired: only part of the answers are here.
            </p>
          )}
          {waiting && (
            <p className="flex items-center gap-2 text-sm text-slate-600">
              <Spinner />
              {analysis.attempts > 0 ? `Trying again after an error (${analysis.attempts} so far).` : 'Reading the transcript…'}
            </p>
          )}
          {analysis.reason && !waiting && <p className="text-sm text-slate-700">{analysis.reason}</p>}
          {analysis.completed_at && !waiting && (
            <p className="text-xs text-slate-500">
              Analysed {formatUtc(analysis.completed_at)}
              {analysis.model && ` · read by ${analysis.model}`}
            </p>
          )}
        </div>
        <div className="flex flex-col items-end gap-1">
          <Button variant="secondary" onClick={() => rerun.mutate(analysis.id)} isLoading={rerun.isPending} disabled={waiting}>
            Analyse again
          </Button>
          {rerun.isError && (
            <span role="alert" className="max-w-64 text-right text-xs text-red-600">
              {friendlyError(rerun.error, 're-run call analyses')}
            </span>
          )}
        </div>
      </div>
      <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        AI suggestion — a person decides. The score is out of the selection criteria the call covered; the ones the team
        assesses itself (such as interview rounds) aren't asked in a call and don't count here. Every quote below was
        checked against the candidate's own words in the transcript: an answer without one counts as not found.
      </p>
    </section>
  )
}

function Quote({ answer }: { answer: CallAnswer }) {
  return (
    <>
      {answer.answer ? <p className="text-slate-900">{answer.answer}</p> : <p className="text-slate-400">—</p>}
      {answer.evidence && (
        <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 text-xs text-slate-600 italic">“{answer.evidence}”</blockquote>
      )}
    </>
  )
}

function Answers({ answers }: { answers: CallAnswer[] }) {
  const criteria = answers.filter((answer) => answer.kind === 'CRITERION')
  const questions = answers.filter((answer) => answer.kind === 'QUESTION')
  if (answers.length === 0) return null
  return (
    <>
      {criteria.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-slate-900">Selection criteria</h2>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <caption className="sr-only">What the candidate said for each selection criterion</caption>
              <thead className="bg-slate-50 text-left text-xs font-medium tracking-wide text-slate-500 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">Criterion</th>
                  <th scope="col" className="px-4 py-3">Expected</th>
                  <th scope="col" className="px-4 py-3">The candidate said</th>
                  <th scope="col" className="px-4 py-3">Result</th>
                  <th scope="col" className="px-4 py-3 text-right">Points</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 align-top">
                {criteria.map((answer) => (
                  <tr key={answer.item_id}>
                    <td className="px-4 py-3 font-medium text-slate-900">{answer.question}</td>
                    <td className="px-4 py-3 text-slate-700">
                      {answer.type ? expectedText({ ...answer, type: answer.type }) : '—'}
                    </td>
                    <td className="max-w-md px-4 py-3"><Quote answer={answer} /></td>
                    <td className="px-4 py-3">
                      {answer.outcome ? (
                        <DataTableBadge variant={OUTCOME_VARIANT[answer.outcome]}>{OUTCOME_LABELS[answer.outcome]}</DataTableBadge>
                      ) : (
                        <DataTableBadge variant="default">Assessed by the team</DataTableBadge>
                      )}
                      {answer.note && answer.outcome && <p className="mt-1 text-xs text-slate-500">{answer.note}</p>}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap tabular-nums">
                      {answer.outcome === null ? (
                        <span className="text-slate-400" title="Not part of the call's score">
                          — <span className="text-xs">(of {answer.weightage ?? 0})</span>
                        </span>
                      ) : answer.weightage === null ? (
                        <span className="text-slate-400">—</span>
                      ) : (
                        <>
                          <span className="font-medium text-slate-900">{formatPoints(answer.points)}</span>
                          <span className="text-slate-500"> / {answer.weightage}</span>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {questions.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-slate-900">Questions</h2>
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
            {questions.map((answer) => (
              <li key={answer.item_id} className="grid gap-1 px-4 py-3 text-sm sm:grid-cols-2 sm:gap-4">
                <p className="font-medium text-slate-900">{answer.question}</p>
                <div><Quote answer={answer} /></div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

function Transcript({ invitation, candidateName }: { invitation: Invitation; candidateName: string }) {
  const transcripts = useCallTranscripts(invitation.calls)
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-slate-900">Transcript</h2>
      {invitation.calls.map((call, index) => {
        const detail = transcripts[index]
        return (
          <div key={call.id} className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
            <p className="text-sm text-slate-500">
              Call {index + 1} · {formatUtc(call.started_at)}
              {call.ended_at ? ` · ${call.end_reason ? END_REASON_LABELS[call.end_reason] : 'Ended'}` : ' · in progress'}
            </p>
            {detail.isPending ? (
              <Loading text="Loading the transcript…" />
            ) : detail.isError ? (
              <p role="alert" className="text-sm text-slate-700">{friendlyError(detail.error, 'view call transcripts')}</p>
            ) : detail.data.turns.length === 0 ? (
              <p className="text-sm text-slate-400">Nothing was said in this call.</p>
            ) : (
              <ol className="space-y-2 text-sm">
                {detail.data.turns.map((turn) => (
                  <li key={turn.seq} className="grid gap-1 sm:grid-cols-[9rem_1fr] sm:gap-3">
                    <span className={turn.speaker === 'BOT' ? 'font-medium text-slate-500' : 'font-medium text-brand-700'}>
                      {turn.speaker === 'BOT' ? 'AI interviewer' : candidateName}
                    </span>
                    <span className="text-slate-800">{turn.text}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )
      })}
    </section>
  )
}

function Loading({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 text-slate-500">
      <Spinner /> {text}
    </div>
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
