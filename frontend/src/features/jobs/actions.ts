import type { JobAction } from '@/services/api/jobs'

export interface ActionSpec {
  label: string
  variant: 'primary' | 'secondary' | 'danger'
  /** Ask first (with an optional reason when `reason` is set). */
  confirm?: { question: string; confirmLabel: string; reason?: boolean }
  /** Finishes "You don't have permission to …" */
  permission: string
}

/** Buttons in display order. Which ones show comes from the job's `allowed_actions`. */
export const ACTION_SPECS: Partial<Record<JobAction, ActionSpec>> = {
  submit: { label: 'Send for approval', variant: 'primary', permission: 'submit jobs' },
  publish: { label: 'Publish', variant: 'primary', permission: 'publish jobs' },
  resume: { label: 'Resume', variant: 'primary', permission: 'resume jobs' },
  withdraw: {
    label: 'Withdraw approval',
    variant: 'secondary',
    permission: 'withdraw jobs',
    confirm: { question: 'Withdraw the approval request? The job goes back to draft.', confirmLabel: 'Withdraw', reason: true },
  },
  hold: {
    label: 'Put on hold',
    variant: 'secondary',
    permission: 'put jobs on hold',
    confirm: { question: 'Put this job on hold?', confirmLabel: 'Put on hold', reason: true },
  },
  create_new_version: {
    label: 'Create new version',
    variant: 'secondary',
    permission: 'create job versions',
    confirm: {
      question: 'Create a new draft version to change this job? It needs approval again before it replaces this one.',
      confirmLabel: 'Create version',
    },
  },
  cancel: {
    label: 'Cancel job',
    variant: 'danger',
    permission: 'cancel jobs',
    confirm: { question: 'Cancel this job? This can’t be undone.', confirmLabel: 'Cancel job', reason: true },
  },
}
