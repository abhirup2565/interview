import { fromValues, needsWeightage, resumeItems, toItem, validateCriteriaRow, weightTotal } from '@/features/jobs/criteria'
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
  it('totals every criterion that has a weightage', () => {
    expect(weightTotal([])).toEqual({ total: 0, hasWeights: false })
    expect(
      weightTotal([
        row({ weightage: 50 }),
        row({ selection_criteria_id: 2, type: 'RANGE', weightage: 30 }),
        row({ selection_criteria_id: 3, type: 'YES_NO', expected_yes_no: true, weightage: 20 }),
        row({ selection_criteria_id: 4, type: 'YES_NO', expected_yes_no: false }), // not required: no weightage
      ]),
    ).toEqual({ total: 100, hasWeights: true })
  })

  it('knows which criteria take a weightage', () => {
    expect(needsWeightage('WEIGHTED', null)).toBe(true)
    expect(needsWeightage('RANGE', null)).toBe(true)
    expect(needsWeightage('YES_NO', true)).toBe(true)
    expect(needsWeightage('YES_NO', false)).toBe(false)
  })

  it('keeps only the fields each type uses', () => {
    expect(fromValues('RANGE', 4, { expected_min: 3, expected_max: '8', weightage: 10, expected_answer: 'x' })).toEqual({
      selection_criteria_id: 4,
      expected_min: 3,
      expected_max: 8,
      weightage: 10,
    })
    expect(fromValues('YES_NO', 5, { expected_yes_no: 'yes', weightage: '20' })).toEqual({
      selection_criteria_id: 5,
      expected_yes_no: true,
      weightage: 20,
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
    expect(toItem(row({ type: 'RANGE', expected_min: '3.00', expected_max: '8.00', weightage: 30 }))).toEqual({
      selection_criteria_id: 1,
      expected_min: 3,
      expected_max: 8,
      weightage: 30,
    })
    expect(toItem(row({ type: 'YES_NO', expected_yes_no: true, weightage: 20 }))).toEqual({
      selection_criteria_id: 1,
      expected_yes_no: true,
      weightage: 20,
    })
  })

  it('checks a row against its type', () => {
    expect(validateCriteriaRow(undefined, {})).toEqual({})
    expect(validateCriteriaRow('RANGE', { expected_min: null, expected_max: 5, weightage: 10 })).toEqual({
      expected_min: 'Enter the minimum',
    })
    expect(validateCriteriaRow('RANGE', { expected_min: 9, expected_max: 5, weightage: 10 })).toEqual({
      expected_max: "Can't be less than the minimum",
    })
    expect(validateCriteriaRow('RANGE', { expected_min: 1, expected_max: 5 })).toEqual({ weightage: 'Enter 1 to 100' })
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: null, weightage: 10 })).toEqual({ expected_yes_no: 'Choose yes or no' })
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: 'yes' })).toEqual({ weightage: 'Enter 1 to 100' })
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: 'yes', weightage: 20 })).toEqual({})
    // An expected "No" means not required: no weightage.
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: 'no' })).toEqual({})
    expect(validateCriteriaRow('YES_NO', { expected_yes_no: 'no', weightage: 5 })).toEqual({
      weightage: 'Leave empty: “No” means not required',
    })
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
      resume({ resume_criteria_id: 2, type: 'RANGE', is_set: true, expected_min: '1.00', expected_max: '5.00', weightage: 20 }),
      resume({ resume_criteria_id: 3, type: 'YES_NO' }), // not set yet
    ]
    // Saved rows are kept; unset ones are left out.
    expect(resumeItems(rows)).toEqual([
      { resume_criteria_id: 1, weightage: 60, expected_answer: 'Django' },
      { resume_criteria_id: 2, expected_min: 1, expected_max: 5, weightage: 20 },
    ])
    // Setting the third adds it, in group order.
    expect(resumeItems(rows, 3, { expected_yes_no: 'yes', weightage: 20 })).toEqual([
      { resume_criteria_id: 1, weightage: 60, expected_answer: 'Django' },
      { resume_criteria_id: 2, expected_min: 1, expected_max: 5, weightage: 20 },
      { resume_criteria_id: 3, expected_yes_no: true, weightage: 20 },
    ])
    // Clearing one leaves it out.
    expect(resumeItems(rows, 1, null)).toEqual([{ resume_criteria_id: 2, expected_min: 1, expected_max: 5, weightage: 20 }])
  })
})
