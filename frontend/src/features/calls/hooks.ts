import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'

import { callAnalysesApi, invitationsApi, type CallSummary } from '@/services/api/screeningCalls'

export const callKeys = {
  invitations: (applicationId: number) => ['call-invitations', applicationId] as const,
  call: (callId: number) => ['calls', callId] as const,
  analysis: (applicationId: number, invitationId: number) => ['call-analyses', applicationId, invitationId] as const,
}

/** Waiting states are checked often: the email going out, a call in progress, an analysis running. */
const WAITING_REFRESH_MS = 5_000

export const useInvitations = (applicationId: number) =>
  useQuery({
    queryKey: callKeys.invitations(applicationId),
    queryFn: () => invitationsApi.forApplication(applicationId),
    enabled: Number.isInteger(applicationId) && applicationId > 0,
    refetchInterval: (query) =>
      query.state.data?.some((item) => item.status === 'INVITED' || item.status === 'STARTED') ? WAITING_REFRESH_MS : false,
  })

export const useCallTranscripts = (calls: CallSummary[]) =>
  useQueries({
    queries: calls.map((call) => ({
      queryKey: callKeys.call(call.id),
      queryFn: () => invitationsApi.call(call.id),
      refetchInterval: call.ended_at === null ? WAITING_REFRESH_MS : (false as const),
    })),
  })

/** The analysis of an invitation whose calls are over (null until Screening has queued one). */
export const useCallAnalysis = (applicationId: number, invitationId: number | undefined, callsOver: boolean) =>
  useQuery({
    queryKey: callKeys.analysis(applicationId, invitationId ?? 0),
    queryFn: () => callAnalysesApi.forInvitation(applicationId, invitationId!),
    enabled: invitationId !== undefined && callsOver,
    refetchInterval: (query) => {
      const analysis = query.state.data
      return analysis === null || analysis?.status === 'PENDING' ? WAITING_REFRESH_MS : false
    },
  })

export function useInvite(applicationId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => invitationsApi.invite(applicationId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: callKeys.invitations(applicationId) }),
  })
}

export function useCancelInvitation(applicationId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (invitationId: number) => invitationsApi.cancel(invitationId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: callKeys.invitations(applicationId) }),
  })
}

export function useRerunCallAnalysis(applicationId: number, invitationId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (analysisId: number) => callAnalysesApi.rerun(analysisId),
    onSuccess: async (analysis) => {
      queryClient.setQueryData(callKeys.analysis(applicationId, invitationId), analysis)
      await queryClient.invalidateQueries({ queryKey: ['applications'] })
    },
  })
}
