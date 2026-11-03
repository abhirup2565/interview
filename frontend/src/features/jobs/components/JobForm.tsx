import { useMemo, useState, type FormEvent } from 'react'

import { Button } from '@/components/common/Button'
import { DataTableEditError } from '@/components/data-table'
import { useAuthorisationTemplates } from '@/features/authorisation/hooks'
import { ErrorAlert, SavedNote, SelectField, TextField } from '@/features/jobs/components/fields'
import {
  validateJob,
  type JobFormErrors,
  type JobFormValues,
} from '@/features/jobs/job-form'
import { formatSalary, WORK_MODE_LABELS } from '@/features/jobs/status'
import { useQuestionGroups } from '@/features/question-bank/hooks'
import { useResumeGroups } from '@/features/resume-criteria/hooks'
import { friendlyError, isForbidden, toEditError } from '@/lib/api-errors'
import type { WorkMode } from '@/services/api/jobs'

const WORK_MODE_OPTIONS = (Object.keys(WORK_MODE_LABELS) as WorkMode[]).map((mode) => ({
  label: WORK_MODE_LABELS[mode],
  value: mode,
}))

interface JobFormProps {
  initial: JobFormValues
  /** Read-only when the job's status doesn't allow edits. */
  readOnly?: boolean
  submitLabel: string
  /** Save; throw to show the error. */
  onSubmit: (values: JobFormValues) => Promise<unknown>
  onCancel?: () => void
  /** Shown after a successful save (edit mode). */
  savedMessage?: string
}

/** The job's main fields, for creating a job and on its Details tab. */
export function JobForm({ initial, readOnly = false, submitLabel, onSubmit, onCancel, savedMessage }: JobFormProps) {
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<JobFormErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  const groups = useQuestionGroups()
  const resumeGroups = useResumeGroups()
  const templates = useAuthorisationTemplates()
  // Without permission to read templates, the code can still be typed.
  const templatesBlocked = templates.isError && isForbidden(templates.error)

  const groupOptions = useMemo(
    () => (groups.data ?? []).map((group) => ({ label: `${group.code} (${group.questions.length} questions)`, value: String(group.id) })),
    [groups.data],
  )
  const resumeGroupOptions = useMemo(
    () =>
      (resumeGroups.data ?? []).map((group) => ({
        label: `${group.code} (${group.criteria.length} criteria)`,
        value: String(group.id),
      })),
    [resumeGroups.data],
  )
  const templateOptions = useMemo(() => {
    const options = (templates.data ?? []).map((template) => ({
      label: template.steps.length
        ? `${template.code}: ${template.steps.map((step) => step.approver_label).join(' → ')}`
        : `${template.code} (no steps yet)`,
      value: template.code,
    }))
    // Keep the current value selectable even if it isn't listed.
    if (values.authorisation_template_code && !options.some((o) => o.value === values.authorisation_template_code)) {
      options.unshift({ label: values.authorisation_template_code, value: values.authorisation_template_code })
    }
    return options
  }, [templates.data, values.authorisation_template_code])

  const set = (field: keyof JobFormValues) => (event: { target: { value: string } }) => {
    setValues((current) => ({ ...current, [field]: event.target.value }))
    // The work mode decides whether a location is needed, so its error is cleared too.
    setErrors((current) => ({ ...current, [field]: undefined, ...(field === 'work_mode' ? { location: undefined } : {}) }))
    setSaved(false)
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setFormError(null)
    const found = validateJob(values)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    try {
      await onSubmit(values)
      setSaved(true)
    } catch (error) {
      const editError = toEditError(error)
      if (editError instanceof DataTableEditError && Object.keys(editError.fieldErrors).length > 0) {
        setErrors(editError.fieldErrors as JobFormErrors)
      }
      setFormError(friendlyError(error, 'change jobs'))
    } finally {
      setSaving(false)
    }
  }

  const salaryPreview =
    values.salary_min && values.salary_max && !errors.salary_min && !errors.salary_max
      ? formatSalary(values.salary_min, values.salary_max)
      : undefined
  const remote = values.work_mode === 'REMOTE'

  return (
    <form onSubmit={submit} noValidate className="space-y-6" aria-label="Job details">
      <fieldset disabled={readOnly || saving} className="grid gap-5 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <TextField label="Title" value={values.title} onChange={set('title')} maxLength={150} error={errors.title}
            placeholder="e.g. Senior Backend Engineer" required />
        </div>
        <TextField label="Minimum salary (₹ a year)" inputMode="decimal" value={values.salary_min}
          onChange={set('salary_min')} error={errors.salary_min} placeholder="1000000" />
        <TextField label="Maximum salary (₹ a year)" inputMode="decimal" value={values.salary_max}
          onChange={set('salary_max')} error={errors.salary_max} placeholder="1800000" hint={salaryPreview} />
        <TextField label="Vacancies" type="number" min={1} max={10000} value={values.vacancy} onChange={set('vacancy')}
          error={errors.vacancy} />
        <TextField label="Working days a week" type="number" min={1} max={7} value={values.working_days}
          onChange={set('working_days')} error={errors.working_days} />
        <SelectField label="Work mode" options={WORK_MODE_OPTIONS} value={values.work_mode} onChange={set('work_mode')}
          error={errors.work_mode} />
        <TextField label={remote ? 'Location (optional for remote)' : 'Location'} value={values.location}
          onChange={set('location')} maxLength={150} error={errors.location} placeholder="e.g. Pune" />
        <SelectField label="Question group" options={groupOptions} placeholder="None" value={values.question_group_id}
          onChange={set('question_group_id')} error={errors.question_group_id}
          hint={groups.isError ? friendlyError(groups.error, 'view question groups') : 'Questions attached to this job.'} />
        <SelectField label="Resume criteria group" options={resumeGroupOptions} placeholder="None"
          value={values.resume_criteria_group_id} onChange={set('resume_criteria_group_id')}
          error={errors.resume_criteria_group_id}
          hint={resumeGroups.isError ? friendlyError(resumeGroups.error, 'view resume criteria groups') : 'Used to shortlist candidates from their resumes.'} />
        {templatesBlocked ? (
          <TextField label="Approval template" value={values.authorisation_template_code}
            onChange={set('authorisation_template_code')} error={errors.authorisation_template_code}
            hint="The approval chain this job goes through." />
        ) : (
          <SelectField label="Approval template" options={templateOptions} value={values.authorisation_template_code}
            onChange={set('authorisation_template_code')} error={errors.authorisation_template_code}
            hint="The approval chain this job goes through." />
        )}
      </fieldset>

      {formError && <ErrorAlert>{formError}</ErrorAlert>}
      {!readOnly && (
        <div className="flex flex-wrap items-center justify-end gap-3">
          {saved && savedMessage && <SavedNote>{savedMessage}</SavedNote>}
          {onCancel && (
            <Button variant="ghost" onClick={onCancel} disabled={saving}>
              Cancel
            </Button>
          )}
          <Button type="submit" isLoading={saving}>
            {submitLabel}
          </Button>
        </div>
      )}
    </form>
  )
}
