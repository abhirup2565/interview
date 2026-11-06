import { useDownloadCv } from '@/features/candidates/hooks'
import { friendlyError } from '@/lib/api-errors'
import { cn } from '@/lib/utils'

interface CvButtonProps {
  applicationId: number
  filename: string
  className?: string
}

/** Downloads an application's resume (with the user's token) under the name the candidate sent. */
export function CvButton({ applicationId, filename, className }: CvButtonProps) {
  const download = useDownloadCv()
  return (
    <span className={cn('inline-flex flex-col items-start gap-1', className)}>
      <button
        type="button"
        onClick={() => download.mutate({ applicationId, filename })}
        disabled={download.isPending}
        className="inline-flex max-w-56 items-center gap-1.5 truncate rounded-md px-2 py-1 text-sm font-medium text-brand-700 hover:bg-brand-50 hover:underline disabled:opacity-60"
        title={`Download ${filename}`}
      >
        <svg viewBox="0 0 20 20" width={16} height={16} fill="none" stroke="currentColor" strokeWidth={1.7} aria-hidden>
          <path d="M10 3v9m0 0-3.5-3.5M10 12l3.5-3.5M4 14.5V16a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-1.5" strokeLinecap="round" />
        </svg>
        <span className="truncate">{download.isPending ? 'Downloading…' : filename}</span>
      </button>
      {download.isError && (
        <span role="alert" className="text-xs text-red-600">
          {friendlyError(download.error, 'download resumes')}
        </span>
      )}
    </span>
  )
}
