import { act, renderHook } from '@testing-library/react'

import { useDebouncedCallback } from '@/hooks/useDebouncedCallback'

describe('useDebouncedCallback', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('calls once with the latest arguments after the delay', () => {
    const callback = vi.fn()
    const { result } = renderHook(() => useDebouncedCallback(callback, 300))

    act(() => {
      result.current.run('a')
      result.current.run('ab')
      vi.advanceTimersByTime(299)
    })
    expect(callback).not.toHaveBeenCalled()

    act(() => vi.advanceTimersByTime(1))
    expect(callback).toHaveBeenCalledTimes(1)
    expect(callback).toHaveBeenCalledWith('ab')
  })

  it('flushes immediately and cancels pending calls', () => {
    const callback = vi.fn()
    const { result } = renderHook(() => useDebouncedCallback(callback, 300))

    act(() => {
      result.current.run('x')
      result.current.flush()
    })
    expect(callback).toHaveBeenCalledWith('x')

    act(() => {
      result.current.run('y')
      result.current.cancel()
      vi.advanceTimersByTime(500)
    })
    expect(callback).toHaveBeenCalledTimes(1)
  })

  it('uses the latest callback and drops pending calls on unmount', () => {
    const first = vi.fn()
    const second = vi.fn()
    const { result, rerender, unmount } = renderHook(({ callback }) => useDebouncedCallback(callback, 100), {
      initialProps: { callback: first },
    })

    act(() => result.current.run(1))
    rerender({ callback: second })
    act(() => vi.advanceTimersByTime(100))
    expect(first).not.toHaveBeenCalled()
    expect(second).toHaveBeenCalledWith(1)

    act(() => result.current.run(2))
    unmount()
    act(() => vi.advanceTimersByTime(100))
    expect(second).toHaveBeenCalledTimes(1)
  })

  it('calls immediately when the delay is zero', () => {
    const callback = vi.fn()
    const { result } = renderHook(() => useDebouncedCallback(callback, 0))
    act(() => result.current.run('now'))
    expect(callback).toHaveBeenCalledWith('now')
  })
})
