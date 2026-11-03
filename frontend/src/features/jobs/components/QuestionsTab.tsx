import { Link } from 'react-router'

import { Spinner } from '@/components/common/Spinner'
import { ErrorAlert } from '@/features/jobs/components/fields'
import { useQuestionGroup } from '@/features/question-bank/hooks'
import { friendlyError } from '@/lib/api-errors'
import type { Job } from '@/services/api/jobs'

/** The questions attached to the job (through its question group). Answers are collected elsewhere. */
export function QuestionsTab({ job }: { job: Job }) {
  const group = useQuestionGroup(job.question_group?.id)

  if (!job.question_group) {
    return (
      <p className="rounded-lg border border-slate-200 bg-white p-5 text-sm text-slate-600">
        This job has no question group.{' '}
        {job.is_editable && (
          <Link to="?tab=details" className="font-medium text-brand-700 hover:underline">
            Choose one on the Details tab.
          </Link>
        )}
      </p>
    )
  }
  if (group.isPending) {
    return (
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Spinner /> Loading questions…
      </div>
    )
  }
  if (group.isError) return <ErrorAlert>{friendlyError(group.error, 'view question groups')}</ErrorAlert>

  const questions = group.data.questions
  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5" aria-labelledby="job-questions-title">
      <div>
        <h3 id="job-questions-title" className="text-sm font-semibold text-slate-900">
          Questions from {group.data.code}
        </h3>
        <p className="text-sm text-slate-500">
          These questions are attached to the job. To change them, edit the group in the Question bank
          {job.is_editable ? ' or pick another group on the Details tab' : ''}.
        </p>
      </div>
      {questions.length === 0 ? (
        <p className="text-sm text-slate-600">This group has no questions.</p>
      ) : (
        <ol className="divide-y divide-slate-100" aria-label="Job questions">
          {questions.map((item, index) => (
            <li key={item.question_id} className="flex items-baseline gap-3 py-2.5 text-sm">
              <span className="w-6 shrink-0 text-right text-slate-400">{index + 1}.</span>
              <span className="flex-1 text-slate-900">{item.question}</span>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{item.category}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
