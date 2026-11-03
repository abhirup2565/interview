import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authorisationKeys } from '@/features/authorisation/hooks'
import {
  jobsApi,
  type CriteriaItem,
  type Job,
  type JobFields,
  type JobListParams,
  type ResumeCriteriaItem,
} from '@/services/api/jobs'

export const jobKeys = {
  all: ['jobs'] as const,
  lists: ['jobs', 'list'] as const,
  list: (params: JobListParams) => ['jobs', 'list', params] as const,
  job: (id: number) => ['jobs', 'one', id] as const,
  history: (id: number) => ['jobs', 'history', id] as const,
  versions: (code: string) => ['jobs', 'versions', code] as const,
  statuses: ['jobs', 'statuses'] as const,
}

// ---------- Queries ----------

export const useJobs = (params: JobListParams) =>
  useQuery({ queryKey: jobKeys.list(params), queryFn: () => jobsApi.list(params) })

export const useJob = (id: number) =>
  useQuery({
    queryKey: jobKeys.job(id),
    queryFn: () => jobsApi.get(id),
    enabled: Number.isInteger(id) && id > 0,
    // While approval is pending, check now and then: the backend moves the job on by itself.
    refetchInterval: (query) => (query.state.data?.status.code === 'PENDING_APPROVAL' ? 10_000 : false),
  })

export const useJobHistory = (id: number, status?: string) =>
  useQuery({
    // The status is part of the key so history reloads when the job moves on.
    queryKey: [...jobKeys.history(id), status],
    queryFn: () => jobsApi.history(id),
    enabled: Number.isInteger(id) && id > 0,
  })

export const useJobVersions = (code: string | undefined) =>
  useQuery({ queryKey: jobKeys.versions(code ?? ''), queryFn: () => jobsApi.versions(code as string), enabled: !!code })

export const useJobStatuses = () =>
  useQuery({ queryKey: jobKeys.statuses, queryFn: jobsApi.statuses, staleTime: Infinity })

// ---------- Mutations ----------

/**
 * Every job change returns the updated job: put it in the cache, then refresh
 * the lists, its history and versions. Approval actions also refresh the
 * Approvals screens (inbox badge etc.).
 */
function useJobMutation<TArgs>(mutationFn: (args: TArgs) => Promise<Job>, options: { approvals?: boolean } = {}) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: async (job) => {
      queryClient.setQueryData(jobKeys.job(job.id), job)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: jobKeys.lists }),
        queryClient.invalidateQueries({ queryKey: jobKeys.history(job.id) }),
        queryClient.invalidateQueries({ queryKey: jobKeys.versions(job.job_code) }),
        options.approvals ? queryClient.invalidateQueries({ queryKey: authorisationKeys.all }) : undefined,
      ])
    },
  })
}

export const useCreateJob = () => useJobMutation((fields: JobFields) => jobsApi.create(fields))
export const useUpdateJob = () =>
  useJobMutation(({ id, changes }: { id: number; changes: Partial<JobFields> }) => jobsApi.update(id, changes))
export const useSetCriteria = () =>
  useJobMutation(({ id, items }: { id: number; items: CriteriaItem[] }) => jobsApi.setCriteria(id, items))
export const useSetResumeCriteria = () =>
  useJobMutation(({ id, items }: { id: number; items: ResumeCriteriaItem[] }) => jobsApi.setResumeCriteria(id, items))
export const useUploadJd = () =>
  useJobMutation(({ id, file, onProgress }: { id: number; file: File; onProgress?: (percent: number) => void }) =>
    jobsApi.uploadJd(id, file, onProgress),
  )

export const useSubmitJob = () => useJobMutation((id: number) => jobsApi.submit(id), { approvals: true })
export const useWithdrawJob = () =>
  useJobMutation(({ id, reason }: { id: number; reason?: string }) => jobsApi.withdraw(id, reason), { approvals: true })
export const usePublishJob = () => useJobMutation((id: number) => jobsApi.publish(id))
export const useHoldJob = () =>
  useJobMutation(({ id, reason }: { id: number; reason?: string }) => jobsApi.hold(id, reason))
export const useResumeJob = () => useJobMutation((id: number) => jobsApi.resume(id))
export const useCancelJob = () =>
  useJobMutation(({ id, reason }: { id: number; reason?: string }) => jobsApi.cancel(id, reason), { approvals: true })
export const useCreateJobVersion = () => useJobMutation((id: number) => jobsApi.createNewVersion(id))
