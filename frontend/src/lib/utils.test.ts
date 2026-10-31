import { cn, initials } from '@/lib/utils'

describe('cn', () => {
  it('joins classes and lets later Tailwind classes win', () => {
    const isHidden: boolean = false
    expect(cn('px-2 text-sm', isHidden && 'hidden', 'px-4')).toBe('text-sm px-4')
  })
})

describe('initials', () => {
  it('takes the first letter of the first two words', () => {
    expect(initials('ada  lovelace byron')).toBe('AL')
    expect(initials('Admin')).toBe('A')
  })
})
