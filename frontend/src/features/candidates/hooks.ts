import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'

import {
  applicationsApi,
  candidatesApi,
  type ApplicationListParams,
  type PageParams,
} from '@/services/api/candidates'
import { inboundEmailsApi, type InboundEmailListParams } from '@/services/api/inboundEmails'

export const candidateKeys = {
  list: (params: PageParams) => ['candidates', 'list', params] as const,
  one: (id: number) => ['candidates', 'one', id] as const,
  applications: (params: ApplicationListParams) => ['applications', 'list', params] as const,
  mails: (params: InboundEmailListParams) => ['inbound-emails', 'list', params] as const,
}

/** New mails arrive by themselves, so these lists refresh now and then. */
const REFRESH_MS = 30_000

export const useCandidates = (params: PageParams) =>
  useQuery({
    queryKey: candidateKeys.list(params),
    queryFn: () => candidatesApi.list(params),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  })

export const useCandidate = (id: number) =>
  useQuery({
    queryKey: candidateKeys.one(id),
    queryFn: () => candidatesApi.get(id),
    enabled: Number.isInteger(id) && id > 0,
  })

export const useApplications = (params: ApplicationListParams) =>
  useQuery({
    queryKey: candidateKeys.applications(params),
    queryFn: () => applicationsApi.list(params),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  })

export const useInboundEmails = (params: InboundEmailListParams) =>
  useQuery({
    queryKey: candidateKeys.mails(params),
    queryFn: () => inboundEmailsApi.list(params),
    placeholderData: keepPreviousData,
    // FORWARDED mails get their outcome a moment later.
    refetchInterval: (query) => (query.state.data?.items.some((mail) => mail.status === 'FORWARDED') ? 5_000 : REFRESH_MS),
  })

export const useDownloadCv = () =>
  useMutation({
    mutationFn: ({ applicationId, filename }: { applicationId: number; filename?: string }) =>
      applicationsApi.downloadCv(applicationId, filename),
  })
