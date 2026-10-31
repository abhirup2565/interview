import { DataTableEditError } from '@/components/data-table'
import { errorMessage, friendlyError, isForbidden, toEditError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'

describe('api errors', () => {
  it('turns a 403 into a friendly sentence and keeps other messages', () => {
    const forbidden = new ApiError('You do not have permission to READ AUTHORISER', 403)
    expect(isForbidden(forbidden)).toBe(true)
    expect(friendlyError(forbidden, 'view authorisers')).toBe("You don't have permission to view authorisers.")
    expect(friendlyError(new ApiError('Template X already exists', 409), 'create templates')).toBe('Template X already exists')
    expect(isForbidden(new Error('boom'))).toBe(false)
    expect(errorMessage('nope')).toBe('Something went wrong.')
  })

  it('maps 422 field errors to the editing row', () => {
    const error = toEditError(
      new ApiError('Validation error', 422, [{ field: 'body.code', message: 'String should match pattern' }]),
    )
    expect(error).toBeInstanceOf(DataTableEditError)
    expect((error as DataTableEditError).fieldErrors).toEqual({ code: 'String should match pattern' })
  })
})
