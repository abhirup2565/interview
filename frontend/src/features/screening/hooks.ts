import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { applicationsApi } from '@/services/api/candidates'
import { screeningsApi, type ScreeningDetail } from '@/services/api/screenings'

export const screeningKeys = {
  forApplication: (applicationId: number) => ['screenings', 'application', applicationId] as const,
  application: (applicationId: number) => ['applications', 'one', applicationId] as const,
}

/** A screening that's waiting is checked often; a finished one rarely changes. */
const PENDING_REFRESH_MS = 5_000

export const useApplication = (applicationId: number) =>
  useQuery({
    queryKey: screeningKeys.application(applicationId),
    queryFn: () => applicationsApi.get(applicationId),
    enabled: Number.isInteger(applicationId) && applicationId > 0,
  })

export const useApplicationScreening = (applicationId: number) =>
  useQuery({
    queryKey: screeningKeys.forApplication(applicationId),
    queryFn: () => screeningsApi.forApplication(applicationId),
    enabled: Number.isInteger(applicationId) && applicationId > 0,
    refetchInterval: (query) => {
      const screening = query.state.data
      return screening === null || screening?.status === 'PENDING' ? PENDING_REFRESH_MS : false
    },
  })

export function useRerunScreening(applicationId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (screeningId: number) => screeningsApi.rerun(screeningId),
    onSuccess: async (screening: ScreeningDetail) => {
      queryClient.setQueryData(screeningKeys.forApplication(applicationId), screening)
      await queryClient.invalidateQueries({ queryKey: ['applications'] })
    },
  })
}
