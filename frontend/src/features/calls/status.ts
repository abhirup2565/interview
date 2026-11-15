import type { DataTableBadgeVariant } from '@/components/data-table'
import type { ApplicationCall } from '@/services/api/candidates'
import type {
  CallAnalysisStatus,
  CallAnswer,
  CallEndReason,
  Invitation,
  InvitationStatus,
} from '@/services/api/screeningCalls'

export const INVITATION_STATUS_LABELS: Record<InvitationStatus, string> = {
  INVITED: 'Invited, sending email…',
  EMAILED: 'Emailed, not called yet',
  EMAIL_FAILED: 'Email failed',
  STARTED: 'Call started',
  COMPLETED: 'Call completed',
  EXPIRED: 'Link expired',
  CANCELLED: 'Cancelled',
}

export const INVITATION_STATUS_VARIANT: Record<InvitationStatus, DataTableBadgeVariant> = {
  INVITED: 'info',
  EMAILED: 'info',
  EMAIL_FAILED: 'danger',
  STARTED: 'warning',
  COMPLETED: 'success',
  EXPIRED: 'default',
  CANCELLED: 'default',
}

export const END_REASON_LABELS: Record<CallEndReason, string> = {
  COMPLETED: 'Finished',
  CANDIDATE_ENDED: 'Ended by the candidate',
  TIME_LIMIT: 'Time limit reached',
  DROPPED: 'Dropped',
}

export const ANALYSIS_STATUS_LABELS: Record<CallAnalysisStatus | ApplicationCall['status'], string> = {
  PENDING: 'Analysing…',
  DONE: 'Analysed',
  NO_TRANSCRIPT: 'Candidate said nothing',
  NO_CRITERIA: 'Nothing to analyse',
  FAILED: 'Analysis failed',
}

export const ANALYSIS_STATUS_VARIANT: Record<CallAnalysisStatus | ApplicationCall['status'], DataTableBadgeVariant> = {
  PENDING: 'info',
  DONE: 'success',
  NO_TRANSCRIPT: 'warning',
  NO_CRITERIA: 'default',
  FAILED: 'danger',
}

const OPEN: InvitationStatus[] = ['INVITED', 'EMAILED', 'EMAIL_FAILED', 'STARTED']

/** Can the candidate still use this link? (Open status and not past its expiry.) */
export function isOpen(invitation: Invitation, now: Date = new Date()): boolean {
  return OPEN.includes(invitation.status) && new Date(invitation.expires_at) > now
}

/** HR may cancel an open invitation before the candidate has started the call. */
export function canCancel(invitation: Invitation, now: Date = new Date()): boolean {
  return isOpen(invitation, now) && invitation.status !== 'STARTED'
}

/**
 * What a call's score rests on: "On the 3 criteria covered in the call (30 of the job's 100 points).
 * 3 more are assessed by the team." Criteria with no outcome were skipped in the call as the team's
 * own assessment, and are left out of the score.
 */
export function scoreBasis(answers: Pick<CallAnswer, 'kind' | 'outcome' | 'weightage'>[]): string {
  const criteria = answers.filter((answer) => answer.kind === 'CRITERION')
  const covered = criteria.filter((answer) => answer.outcome !== null)
  const weight = (list: typeof criteria) => list.reduce((sum, answer) => sum + (answer.weightage ?? 0), 0)
  const team = criteria.length - covered.length
  const plural = (n: number) => (n === 1 ? 'criterion' : 'criteria')
  return (
    `On the ${covered.length} ${plural(covered.length)} covered in the call (${weight(covered)} of the job's ${weight(criteria)} points).` +
    (team > 0 ? ` ${team} more ${team === 1 ? 'is' : 'are'} assessed by the team.` : '')
  )
}
