import { checkJdFile } from '@/features/jobs/jd-file'
import { formatSalary, JOB_STATUS_CODES, JOB_STATUS_VARIANT, jobCodeLabel, jobStatusLabel } from '@/features/jobs/status'

describe('job status helpers', () => {
  it('labels and colours every status', () => {
    expect(JOB_STATUS_CODES).toHaveLength(7)
    expect(jobStatusLabel('PENDING_APPROVAL')).toBe('Pending approval')
    expect(jobStatusLabel('ON_HOLD')).toBe('On hold')
    expect(JOB_STATUS_VARIANT.PUBLISHED).toBe('success')
    expect(JOB_STATUS_VARIANT.CANCELLED).toBe('danger')
  })

  it('formats salary ranges in rupees', () => {
    expect(formatSalary('1000000.00', '1800000.00')).toBe('₹10,00,000 – ₹18,00,000')
    expect(formatSalary(500000, '500000')).toBe('₹5,00,000')
    expect(formatSalary('abc', 1)).toBe('—')
  })

  it('shows the version after the first', () => {
    expect(jobCodeLabel({ job_code: 'JOB-2026-0001', version: 1 })).toBe('JOB-2026-0001')
    expect(jobCodeLabel({ job_code: 'JOB-2026-0001', version: 3 })).toBe('JOB-2026-0001 · v3')
  })

  it('checks a JD file before uploading', () => {
    expect(checkJdFile({ name: 'JD.PDF', size: 10 })).toBeNull()
    expect(checkJdFile({ name: 'jd.docx', size: 10 })).toBeNull()
    expect(checkJdFile({ name: 'jd.exe', size: 10 })).toMatch(/PDF, DOC or DOCX/)
    expect(checkJdFile({ name: 'jd.pdf', size: 0 })).toMatch(/empty/)
    expect(checkJdFile({ name: 'jd.pdf', size: 5 * 1024 * 1024 + 1 })).toMatch(/5 MB/)
  })
})
