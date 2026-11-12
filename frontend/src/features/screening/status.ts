import type { DataTableBadgeVariant } from '@/components/data-table'
import type { CriterionOutcome, ScreeningResult, ScreeningStatus, Suggestion } from '@/services/api/screenings'

export const SUGGESTION_LABELS: Record<Suggestion, string> = { PASS: 'Pass', BELOW: 'Below' }
export const SUGGESTION_VARIANT: Record<Suggestion, DataTableBadgeVariant> = { PASS: 'success', BELOW: 'warning' }

export const SCREENING_STATUS_LABELS: Record<ScreeningStatus, string> = {
  PENDING: 'Screening…',
  DONE: 'Screened',
  UNREADABLE: 'Unreadable CV',
  NO_CRITERIA: 'No resume criteria',
  FAILED: 'Screening failed',
}

export const SCREENING_STATUS_VARIANT: Record<ScreeningStatus, DataTableBadgeVariant> = {
  PENDING: 'info',
  DONE: 'success',
  UNREADABLE: 'warning',
  NO_CRITERIA: 'default',
  FAILED: 'danger',
}

export const OUTCOME_LABELS: Record<CriterionOutcome, string> = {
  MET: 'Met',
  PARTLY_MET: 'Partly met',
  NOT_MET: 'Not met',
  NOT_FOUND: 'Not found — check',
  NOT_REQUIRED: 'Not required',
}

export const OUTCOME_VARIANT: Record<CriterionOutcome, DataTableBadgeVariant> = {
  MET: 'success',
  PARTLY_MET: 'info',
  NOT_MET: 'danger',
  NOT_FOUND: 'warning',
  NOT_REQUIRED: 'default',
}

/** "75.00" → "75", "7.50" → "7.5". */
export function formatPoints(value: string | number | null): string {
  if (value === null || value === '') return '—'
  return String(Number(value))
}

/** "75 / 100", or with the job's pass mark: "75 · pass mark 60". */
export function scoreText(score: string | null, passMark: number | null): string {
  if (score === null) return '—'
  return passMark === null ? `${formatPoints(score)} / 100` : `${formatPoints(score)} · pass mark ${passMark}`
}

/** What the job expected, in words: "PyTorch", "4–9", "Yes", "No (not required)". */
export function expectedText(result: Pick<ScreeningResult, 'type' | 'expected_min' | 'expected_max' | 'expected_yes_no' | 'expected_answer'>): string {
  if (result.type === 'RANGE') return `${formatPoints(result.expected_min)}–${formatPoints(result.expected_max)}`
  if (result.type === 'YES_NO') return result.expected_yes_no ? 'Yes' : 'No (not required)'
  return result.expected_answer ?? 'Shown in a role or project'
}
