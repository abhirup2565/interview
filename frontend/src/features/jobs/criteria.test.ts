import { fromValues, resumeItems, toItem, validateCriteriaRow, weightTotal } from '@/features/jobs/criteria'
import type { JobCriteria, JobResumeCriteria } from '@/services/api/jobs'

const row = (overrides: Partial<JobCriteria>): JobCriteria => ({
  selection_criteria_id: 1,
  question: 'Q',
  type: 'WEIGHTED',
  expected_min: null,
  expected_max: null,
  expected_yes_no: null,
  expected_answer: null,
  weightage: null,
  ...overrides,
})

describe('job criteria', () => {
  it('totals only weighted criteria', () => {
    expect(weightTotal([])).toEqual({ total: 0, hasWeighted: false })
    expect(
      weightTotal([
        row({ weightage: 60 }),
        row({ selection_criteria_id: 2, weightage: 40 }),
        row({ selection_criteria_id: 3, type: 'RANGE', weightage: 99 }),
      ]),
    ).toEqual({ total: 100, hasWeighted: true })
  })

  it('keeps only the fields each type uses', () => {
    expect(fromValues('RANGE', 4, { expected_min: 3, expected_max: '8', weightage: 10 })).toEqual({
      selection_criteria_id: 4,
      expected_min: 3,
      expected_max: 8,
    })
    expect(fromValues('YES_NO', 5, { expected_yes_no: 'no', expected_answer: 'x' })).toEqual({
      selection_criteria_id: 5,
      expected_yes_no: false,
    })
    expect(fromValues('WEIGHTED', 6, { weightage: 40, expected_answer: '  Strong ', expected_min: 1 })).toEqual({
      selection_criteria_id: 6,
      weightage: 40,
      expected_answer: 'Strong',
    })
    expect(toItem(row({ type: 'RANGE', expected_min: '3.00', expected_max: '8.00' }))).toEqual({
      selection_criteria_id: 1,
      expected_min: 3,
      expected_max: 8,
    })
    expect(toItem(row({ type: 'YES_NO', expected_yes_no: true }))).toEqual({ selection_criteria_id: 1, expected_yes_no: true })
  })

  it('checks a row against its type', () => {
    expect(validateCriteriaRow(undefined, {})).toEqual({})
    expect(validateCriteriaRow('RANGE', { expected_min: null, expected_max: 5 })).toEqual({ expected_min: 'Enter the minimum' })
    expect(validateCriteriaRow('RANGE', { expected_min: 9, expected_max: 5 })).toEqual({
      expected_max: "Can't be less than the minimum",
    })
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: null })).toEqual({ expected_yes_no: 'Choose yes or no' })
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: 'yes' })).toEqual({})
    for (const weightage of [null, 0, 101, 2.5]) {
      expect(validateCriteriaRow('WEIGHTED', { weightage })).toEqual({ weightage: 'Enter 1 to 100' })
    }
    expect(validateCriteriaRow('WEIGHTED', { weightage: 100 })).toEqual({})
  })

  it('builds the resume criteria list to save', () => {
    const resume = (overrides: Partial<JobResumeCriteria>): JobResumeCriteria => ({
      resume_criteria_id: 1,
      question: 'Q',
      category: 'Skills',
      type: 'WEIGHTED',
      is_set: false,
      expected_min: null,
      expected_max: null,
      expected_yes_no: null,
      expected_answer: null,
      weightage: null,
      ...overrides,
    })
    const rows = [
      resume({ resume_criteria_id: 1, is_set: true, weightage: 60, expected_answer: 'Django' }),
      resume({ resume_criteria_id: 2, type: 'RANGE', is_set: true, expected_min: '1.00', expected_max: '5.00' }),
      resume({ resume_criteria_id: 3, type: 'YES_NO' }), // not set yet
    ]
    // Saved rows are kept; unset ones are left out.
    expect(resumeItems(rows)).toEqual([
      { resume_criteria_id: 1, weightage: 60, expected_answer: 'Django' },
      { resume_criteria_id: 2, expected_min: 1, expected_max: 5 },
    ])
    // Setting the third adds it, in group order.
    expect(resumeItems(rows, 3, { expected_yes_no: 'yes' })).toEqual([
      { resume_criteria_id: 1, weightage: 60, expected_answer: 'Django' },
      { resume_criteria_id: 2, expected_min: 1, expected_max: 5 },
      { resume_criteria_id: 3, expected_yes_no: true },
    ])
    // Clearing one leaves it out.
    expect(resumeItems(rows, 1, null)).toEqual([{ resume_criteria_id: 2, expected_min: 1, expected_max: 5 }])
  })
})
