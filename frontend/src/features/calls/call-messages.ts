import type { CallLinkState } from '@/services/api/calls'

/** What the candidate reads when the link can't start a call. */
export const CLOSED_LINK_MESSAGES: Record<Exclude<CallLinkState, 'OPEN'>, { title: string; body: string }> = {
  NOT_FOUND: {
    title: 'This link is not valid',
    body: 'Please check that you opened the full link from the email. If it still does not work, reply to the email.',
  },
  EXPIRED: {
    title: 'This link has expired',
    body: 'The screening call was open for a limited time. Reply to the email if you would still like to talk.',
  },
  COMPLETED: {
    title: 'Your screening call is complete',
    body: 'Thank you for your time. The recruitment team will review the call and be in touch.',
  },
  CANCELLED: {
    title: 'This call was cancelled',
    body: 'The recruitment team cancelled this screening call. They will contact you if anything changes.',
  },
}

/** After a call ends, the link is checked again: this is what the candidate is told. */
export function endedMessage(state: CallLinkState, reachedCall: boolean): { title: string; body: string } {
  if (state !== 'OPEN') return CLOSED_LINK_MESSAGES[state]
  if (!reachedCall) {
    return {
      title: 'The call could not start',
      body: 'If this link is open in another tab or window, close it and try again here. Otherwise please try again in a few minutes.',
    }
  }
  return {
    title: 'The call has ended',
    body: 'You can open this link again any time before it expires to carry on where you left off.',
  }
}
