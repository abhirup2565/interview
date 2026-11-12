import { expectedText, formatPoints, scoreText } from '@/features/screening/status'

const expected = { expected_min: null, expected_max: null, expected_yes_no: null, expected_answer: null }

describe('screening display helpers', () => {
  it('shows points without trailing zeros', () => {
    expect(formatPoints('75.00')).toBe('75')
    expect(formatPoints('7.50')).toBe('7.5')
    expect(formatPoints(null)).toBe('—')
  })

  it('shows a score with or without the pass mark', () => {
    expect(scoreText('55.00', 50)).toBe('55 · pass mark 50')
    expect(scoreText('80.00', null)).toBe('80 / 100')
    expect(scoreText(null, 50)).toBe('—')
  })

  it('says what each type of criterion expected', () => {
    expect(expectedText({ ...expected, type: 'RANGE', expected_min: '4.00', expected_max: '9.00' })).toBe('4–9')
    expect(expectedText({ ...expected, type: 'YES_NO', expected_yes_no: true })).toBe('Yes')
    expect(expectedText({ ...expected, type: 'YES_NO', expected_yes_no: false })).toBe('No (not required)')
    expect(expectedText({ ...expected, type: 'WEIGHTED', expected_answer: 'PyTorch' })).toBe('PyTorch')
    expect(expectedText({ ...expected, type: 'WEIGHTED' })).toBe('Shown in a role or project')
  })
})
