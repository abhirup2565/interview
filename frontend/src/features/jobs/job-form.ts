import type { Job, JobFields, WorkMode } from '@/services/api/jobs'

/** What the form holds: inputs keep text so half-typed numbers aren't lost. */
export interface JobFormValues {
  title: string
  salary_min: string
  salary_max: string
  vacancy: string
  working_days: string
  work_mode: WorkMode
  location: string
  question_group_id: string
  resume_criteria_group_id: string
  authorisation_template_code: string
}

export type JobFormErrors = Partial<Record<keyof JobFormValues, string>>

export const DEFAULT_TEMPLATE = 'JOB_PUBLISH'

export const EMPTY_JOB_FORM: JobFormValues = {
  title: '',
  salary_min: '',
  salary_max: '',
  vacancy: '1',
  working_days: '5',
  work_mode: 'ONSITE',
  location: '',
  question_group_id: '',
  resume_criteria_group_id: '',
  authorisation_template_code: DEFAULT_TEMPLATE,
}

export function jobToForm(job: Job): JobFormValues {
  return {
    title: job.title,
    salary_min: String(Number(job.salary_min)),
    salary_max: String(Number(job.salary_max)),
    vacancy: String(job.vacancy),
    working_days: String(job.working_days),
    work_mode: job.work_mode,
    location: job.location ?? '',
    question_group_id: job.question_group ? String(job.question_group.id) : '',
    resume_criteria_group_id: job.resume_criteria_group ? String(job.resume_criteria_group.id) : '',
    authorisation_template_code: job.authorisation_template_code,
  }
}

const MONEY_PATTERN = /^\d{1,10}(\.\d{1,2})?$/
const isWhole = (value: string) => /^\d+$/.test(value.trim())

/** The same rules the API applies, so most mistakes show before saving. */
export function validateJob(values: JobFormValues): JobFormErrors {
  const errors: JobFormErrors = {}
  if (!values.title.trim()) errors.title = 'Give the job a title'
  else if (values.title.trim().length > 150) errors.title = 'Keep the title under 150 characters'

  const min = values.salary_min.trim()
  const max = values.salary_max.trim()
  if (!MONEY_PATTERN.test(min)) errors.salary_min = 'Enter an amount, e.g. 1000000'
  if (!MONEY_PATTERN.test(max)) errors.salary_max = 'Enter an amount, e.g. 1800000'
  if (!errors.salary_min && !errors.salary_max && Number(min) > Number(max)) {
    errors.salary_max = "The maximum can't be less than the minimum"
  }

  if (!isWhole(values.vacancy) || Number(values.vacancy) < 1 || Number(values.vacancy) > 10000) {
    errors.vacancy = 'Enter at least 1'
  }
  if (!isWhole(values.working_days) || Number(values.working_days) < 1 || Number(values.working_days) > 7) {
    errors.working_days = 'Enter 1 to 7 days a week'
  }
  if (values.work_mode !== 'REMOTE' && !values.location.trim()) {
    errors.location = 'Give a location for an on-site or hybrid job'
  }
  if (values.location.trim().length > 150) errors.location = 'Keep the location under 150 characters'
  if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(values.authorisation_template_code.trim())) {
    errors.authorisation_template_code = 'Choose an approval template'
  }
  return errors
}

/** The API body for a new job. */
export function formToFields(values: JobFormValues): JobFields {
  return {
    title: values.title.trim(),
    salary_min: values.salary_min.trim(),
    salary_max: values.salary_max.trim(),
    vacancy: Number(values.vacancy),
    working_days: Number(values.working_days),
    work_mode: values.work_mode,
    location: values.location.trim() || null,
    question_group_id: values.question_group_id ? Number(values.question_group_id) : null,
    resume_criteria_group_id: values.resume_criteria_group_id ? Number(values.resume_criteria_group_id) : null,
    authorisation_template_code: values.authorisation_template_code.trim().toUpperCase() || null,
  }
}

/** Only the fields that changed, for PATCH. Amounts compare by value ("100" equals "100.00"). */
export function changedFields(before: JobFormValues, after: JobFormValues): Partial<JobFields> {
  const old = formToFields(before)
  const next = formToFields(after)
  const changes: Partial<JobFields> = {}
  for (const key of Object.keys(next) as (keyof JobFields)[]) {
    const same =
      key === 'salary_min' || key === 'salary_max' ? Number(old[key]) === Number(next[key]) : old[key] === next[key]
    if (!same) (changes as Record<string, unknown>)[key] = next[key]
  }
  return changes
}
