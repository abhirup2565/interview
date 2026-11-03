import { changedFields, EMPTY_JOB_FORM, formToFields, validateJob, type JobFormValues } from '@/features/jobs/job-form'

const valid: JobFormValues = {
  ...EMPTY_JOB_FORM,
  title: '  Backend Engineer ',
  salary_min: '1000000',
  salary_max: '1800000.50',
  location: 'Pune',
}

describe('job form', () => {
  it('accepts a complete job and builds the API body', () => {
    expect(validateJob(valid)).toEqual({})
    expect(
      formToFields({ ...valid, question_group_id: '3', resume_criteria_group_id: '4', authorisation_template_code: ' job_publish ' }),
    ).toEqual({
      title: 'Backend Engineer',
      salary_min: '1000000',
      salary_max: '1800000.50',
      vacancy: 1,
      working_days: 5,
      work_mode: 'ONSITE',
      location: 'Pune',
      question_group_id: 3,
      resume_criteria_group_id: 4,
      authorisation_template_code: 'JOB_PUBLISH',
    })
  })

  it('mirrors the server rules', () => {
    expect(validateJob({ ...valid, title: ' ' }).title).toBe('Give the job a title')
    expect(validateJob({ ...valid, salary_min: '2000000' }).salary_max).toBe("The maximum can't be less than the minimum")
    expect(validateJob({ ...valid, salary_min: '-5' }).salary_min).toMatch(/amount/)
    expect(validateJob({ ...valid, salary_max: '1.234' }).salary_max).toMatch(/amount/)
    expect(validateJob({ ...valid, vacancy: '0' }).vacancy).toBeDefined()
    expect(validateJob({ ...valid, working_days: '8' }).working_days).toBe('Enter 1 to 7 days a week')
    expect(validateJob({ ...valid, working_days: '2.5' }).working_days).toBeDefined()
    expect(validateJob({ ...valid, authorisation_template_code: '' }).authorisation_template_code).toBeDefined()
  })

  it('needs a location unless the job is remote', () => {
    expect(validateJob({ ...valid, location: ' ', work_mode: 'HYBRID' }).location).toMatch(/location/)
    expect(validateJob({ ...valid, location: '', work_mode: 'REMOTE' })).toEqual({})
    expect(formToFields({ ...valid, location: '  ', work_mode: 'REMOTE' }).location).toBeNull()
  })

  it('sends only what changed, comparing amounts by value', () => {
    const before = { ...valid, salary_min: '1000000.00' }
    expect(changedFields(before, { ...before, salary_min: '1000000' })).toEqual({})
    expect(changedFields(before, { ...before, vacancy: '3', location: '' })).toEqual({ vacancy: 3, location: null })
  })
})
