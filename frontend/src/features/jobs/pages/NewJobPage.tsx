import { Link, useNavigate } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { JobForm } from '@/features/jobs/components/JobForm'
import { useCreateJob } from '@/features/jobs/hooks'
import { EMPTY_JOB_FORM, formToFields } from '@/features/jobs/job-form'

export function NewJobPage() {
  const navigate = useNavigate()
  const create = useCreateJob()

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link to="/jobs" className="text-sm font-medium text-brand-700 hover:underline">
        ← Back to jobs
      </Link>
      <PageHeader
        title="New job"
        description="Saved as a draft. Next you add selection criteria, resume criteria and the job description, then send it for approval."
      />
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <JobForm
          initial={EMPTY_JOB_FORM}
          submitLabel="Create draft"
          onCancel={() => navigate('/jobs')}
          onSubmit={async (values) => {
            const job = await create.mutateAsync(formToFields(values))
            navigate(`/jobs/${job.id}?tab=criteria`)
          }}
        />
      </section>
    </div>
  )
}
