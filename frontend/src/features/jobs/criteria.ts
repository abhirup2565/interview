import type { DataTableDraft } from '@/components/data-table'
import type { CriteriaItem, ExpectedValues, JobCriteria, JobResumeCriteria, ResumeCriteriaItem } from '@/services/api/jobs'
import type { SelectionCriteriaType } from '@/services/api/questionBank'

export const CRITERIA_TYPE_LABELS: Record<SelectionCriteriaType, string> = {
  WEIGHTED: 'Weighted',
  RANGE: 'Range',
  YES_NO: 'Yes / No',
}

/**
 * Every criterion that scores points has a weightage: Weighted, Range, and Yes / No expecting
 * "Yes". A Yes / No expecting "No" means "not required": it scores nothing and takes none.
 */
export function needsWeightage(type: SelectionCriteriaType, expectedYesNo: boolean | null): boolean {
  return !(type === 'YES_NO' && expectedYesNo === false)
}

/** Sum of every criterion's weightage (must be 100 when there are any). */
export function weightTotal(rows: Pick<JobCriteria, 'weightage'>[]): { total: number; hasWeights: boolean } {
  const weights = rows.map((row) => row.weightage).filter((weight): weight is number => weight !== null)
  return { total: weights.reduce((sum, weight) => sum + weight, 0), hasWeights: weights.length > 0 }
}

/** The expected-answer fields of a saved row, as an editing row would hold them. */
function savedValues(row: Omit<ExpectedValues, 'expected_min' | 'expected_max'> & {
  expected_min: string | null
  expected_max: string | null
}): DataTableDraft {
  return {
    expected_min: row.expected_min,
    expected_max: row.expected_max,
    expected_yes_no: row.expected_yes_no,
    expected_answer: row.expected_answer,
    weightage: row.weightage,
  }
}

/** The API item for a saved row: only the fields its type uses. */
export function toItem(row: JobCriteria): CriteriaItem {
  return fromValues(row.type, row.selection_criteria_id, savedValues(row))
}

const yesNo = (value: unknown): boolean | null => (value === true || value === 'yes' ? true : value === false || value === 'no' ? false : null)
const num = (value: unknown): number | null => (value === null || value === undefined || value === '' ? null : Number(value))

/** The expected-answer fields a criterion's type uses, from an editing row's values. */
export function expectedFrom(type: SelectionCriteriaType, values: DataTableDraft): ExpectedValues {
  if (type === 'RANGE') {
    return { expected_min: num(values.expected_min), expected_max: num(values.expected_max), weightage: num(values.weightage) }
  }
  if (type === 'YES_NO') {
    const expected = yesNo(values.expected_yes_no)
    return needsWeightage(type, expected) ? { expected_yes_no: expected, weightage: num(values.weightage) } : { expected_yes_no: expected }
  }
  return {
    weightage: num(values.weightage),
    expected_answer: typeof values.expected_answer === 'string' && values.expected_answer.trim() ? values.expected_answer.trim() : null,
  }
}

/** Build an item from an editing row's values, keeping only what the type uses. */
export function fromValues(type: SelectionCriteriaType, criteriaId: number, values: DataTableDraft): CriteriaItem {
  return { selection_criteria_id: criteriaId, ...expectedFrom(type, values) }
}

/**
 * The full list to save for a job's resume criteria: every row already set, with
 * `changed` replaced by `values` (or left out when `values` is null, to clear it).
 */
export function resumeItems(
  rows: JobResumeCriteria[],
  changed: number | null = null,
  values: DataTableDraft | null = null,
): ResumeCriteriaItem[] {
  const items: ResumeCriteriaItem[] = []
  for (const row of rows) {
    if (row.resume_criteria_id === changed) {
      if (values) items.push({ resume_criteria_id: row.resume_criteria_id, ...expectedFrom(row.type, values) })
    } else if (row.is_set) {
      items.push({ resume_criteria_id: row.resume_criteria_id, ...expectedFrom(row.type, savedValues(row)) })
    }
  }
  return items
}

/** Per-type checks for an editing row, keyed by field (empty when fine). */
export function validateCriteriaRow(type: SelectionCriteriaType | undefined, values: DataTableDraft): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!type) return errors
  if (type === 'RANGE') {
    const min = num(values.expected_min)
    const max = num(values.expected_max)
    if (min === null) errors.expected_min = 'Enter the minimum'
    if (max === null) errors.expected_max = 'Enter the maximum'
    if (min !== null && max !== null && min > max) errors.expected_max = "Can't be less than the minimum"
  } else if (type === 'YES_NO') {
    if (yesNo(values.expected_yes_no) === null) errors.expected_yes_no = 'Choose yes or no'
  }
  const weight = num(values.weightage)
  if (needsWeightage(type, yesNo(values.expected_yes_no))) {
    if (weight === null || !Number.isInteger(weight) || weight < 1 || weight > 100) errors.weightage = 'Enter 1 to 100'
  } else if (weight !== null) {
    errors.weightage = 'Leave empty: “No” means not required'
  }
  return errors
}
