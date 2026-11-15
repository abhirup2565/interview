import { apiGet, apiGetList, apiPost } from '@/services/api/client'
import { COMMS_BASE_URL } from '@/services/api/calls'
import type { CriterionOutcome } from '@/services/api/screenings'
import { SCREENING_BASE_URL } from '@/services/api/screenings'
import type { SelectionCriteriaType } from '@/services/api/questionBank'
import type { Audit } from '@/services/api/types'

/**
 * Screening calls, for HR (signed in, same token):
 *   comms_and_voice (/api/comms/v1): invitations (COMMS CREATE / READ / UPDATE) and each call's
 *     transcript (COMMS READ)
 *   Screening (/api/screening/v1): each invitation's analysis (SCREENING READ / UPDATE)
 * The candidate's own page uses calls.ts (public, no sign-in).
 */

// ---------- Invitations and transcripts (comms_and_voice) ----------

/** INVITED → EMAILED (or EMAIL_FAILED) → STARTED → COMPLETED; or EXPIRED / CANCELLED. */
export type InvitationStatus = 'INVITED' | 'EMAILED' | 'EMAIL_FAILED' | 'STARTED' | 'COMPLETED' | 'EXPIRED' | 'CANCELLED'
export type CallEndReason = 'COMPLETED' | 'CANDIDATE_ENDED' | 'TIME_LIMIT' | 'DROPPED'

export interface CallSummary {
  id: number
  started_at: string
  ended_at: string | null // null while it runs
  end_reason: CallEndReason | null
  model: string
}

export interface Invitation extends Audit {
  id: number
  application_id: number
  job_id: number
  job_code: string
  job_title: string
  status: InvitationStatus
  expires_at: string
  emailed_at: string | null
  email_error: string | null // why the email couldn't be sent
  calls: CallSummary[]
}

export interface Turn {
  seq: number
  speaker: 'BOT' | 'CANDIDATE'
  text: string
  spoken_at: string
}

export interface CallDetail extends CallSummary {
  invitation_id: number
  application_id: number
  turns: Turn[]
}

const comms = { baseURL: COMMS_BASE_URL }

export const invitationsApi = {
  forApplication: async (applicationId: number): Promise<Invitation[]> =>
    (await apiGetList<Invitation>('/invitations', { ...comms, params: { application_id: applicationId, limit: 20 } })).items,
  /** Emails the candidate a link to the call (sent by the Notification service). */
  invite: (applicationId: number) => apiPost<Invitation>('/invitations', { application_id: applicationId }, comms),
  cancel: (id: number) => apiPost<Invitation>(`/invitations/${id}/cancel`, undefined, comms),
  call: (callId: number) => apiGet<CallDetail>(`/calls/${callId}`, comms),
}

// ---------- Analyses (Screening) ----------

export type CallAnalysisStatus = 'PENDING' | 'DONE' | 'NO_TRANSCRIPT' | 'NO_CRITERIA' | 'FAILED'

export interface CallAnalysis extends Audit {
  id: number
  invitation_id: number
  application_id: number
  job_code: string
  call_ids: string
  complete: boolean // false: the candidate stopped early, part of the answers only
  end_reason: CallEndReason
  status: CallAnalysisStatus
  score: string | null // out of 100 over all selection criteria
  reason: string | null
  model: string | null
  attempts: number
  next_attempt_at: string | null
  completed_at: string | null
}

export interface CallAnswer {
  kind: 'CRITERION' | 'QUESTION'
  item_id: number
  question: string
  type: SelectionCriteriaType | null
  expected_min: string | null
  expected_max: string | null
  expected_yes_no: boolean | null
  expected_answer: string | null
  weightage: number | null
  outcome: CriterionOutcome | null
  points: string | null
  note: string | null
  answer: string | null // what the candidate said, in short
  evidence: string | null // the candidate's exact words
}

export interface CallAnalysisDetail extends CallAnalysis {
  answers: CallAnswer[]
}

const screening = { baseURL: SCREENING_BASE_URL }

export const callAnalysesApi = {
  /** The analysis of one invitation's calls, or null if there is none yet. */
  forInvitation: async (applicationId: number, invitationId: number): Promise<CallAnalysisDetail | null> => {
    const { items } = await apiGetList<CallAnalysis>('/call-analyses', {
      ...screening,
      params: { application_id: applicationId, limit: 50 },
    })
    const match = items.find((item) => item.invitation_id === invitationId)
    return match ? apiGet<CallAnalysisDetail>(`/call-analyses/${match.id}`, screening) : null
  },
  rerun: (id: number) => apiPost<CallAnalysisDetail>(`/call-analyses/${id}/rerun`, undefined, screening),
}
