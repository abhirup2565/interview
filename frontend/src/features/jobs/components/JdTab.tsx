import { useRef, useState } from 'react'

import { Button } from '@/components/common/Button'
import { ErrorAlert, SavedNote } from '@/features/jobs/components/fields'
import { useUploadJd } from '@/features/jobs/hooks'
import { friendlyError } from '@/lib/api-errors'
import { jobsApi, type Job } from '@/services/api/jobs'
import { checkJdFile, JD_EXTENSIONS } from '@/features/jobs/jd-file'

export function JdTab({ job }: { job: Job }) {
  const upload = useUploadJd()
  const input = useRef<HTMLInputElement>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [progress, setProgress] = useState<number | null>(null)
  const [uploaded, setUploaded] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  const choose = async (file: File | undefined) => {
    setUploaded(false)
    setProblem(null)
    if (!file) return
    const reason = checkJdFile(file)
    if (reason) {
      setProblem(reason)
      return
    }
    setProgress(0)
    try {
      await upload.mutateAsync({ id: job.id, file, onProgress: setProgress })
      setUploaded(true)
    } catch (error) {
      setProblem(friendlyError(error, 'upload job descriptions'))
    } finally {
      setProgress(null)
      if (input.current) input.current.value = ''
    }
  }

  const download = async () => {
    setDownloadError(null)
    setDownloading(true)
    try {
      await jobsApi.downloadJd(job.id, job.jd_filename ?? 'job-description')
    } catch (error) {
      setDownloadError(friendlyError(error, 'download job descriptions'))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-medium text-slate-900">Job description file</h3>
          <p className="text-sm text-slate-600">{job.jd_filename ?? 'No file uploaded yet.'}</p>
        </div>
        {job.jd_filename && (
          <Button variant="secondary" isLoading={downloading} onClick={() => void download()}>
            Download
          </Button>
        )}
      </div>
      {downloadError && <ErrorAlert>{downloadError}</ErrorAlert>}

      {job.is_editable ? (
        <div className="space-y-2">
          <label className="block text-sm font-medium text-slate-700" htmlFor="jd-file">
            {job.jd_filename ? 'Replace the file' : 'Upload a file'}
          </label>
          <input
            ref={input}
            id="jd-file"
            type="file"
            accept={JD_EXTENSIONS.join(',')}
            disabled={progress !== null}
            onChange={(event) => void choose(event.target.files?.[0])}
            aria-describedby="jd-file-hint"
            className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
          />
          <p id="jd-file-hint" className="text-xs text-slate-500">
            PDF, DOC or DOCX, up to 5 MB. Saved under JD/{job.job_code}/.
          </p>
          {progress !== null && (
            <div className="space-y-1" role="status">
              <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
              </div>
              <p className="text-xs text-slate-500">Uploading… {progress}%</p>
            </div>
          )}
          {uploaded && <SavedNote>Uploaded.</SavedNote>}
          {problem && <ErrorAlert>{problem}</ErrorAlert>}
        </div>
      ) : (
        <p className="text-sm text-slate-500">
          The file can only be changed while the job is a draft. A new version starts with this file until another is
          uploaded.
        </p>
      )}
    </div>
  )
}
