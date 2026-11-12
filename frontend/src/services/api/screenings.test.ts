import { applicationsApi } from '@/services/api/candidates'
import { http } from '@/services/api/client'
import { screeningsApi } from '@/services/api/screenings'

const page = (data: unknown[]) => ({ data: { data, total_records: data.length } })
const one = (data: unknown) => ({ data: { data } })

describe('screening API', () => {
  afterEach(() => vi.restoreAllMocks())

  it('reads screenings from the Screening service, through the same client (same token)', async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue(page([]))
    await screeningsApi.list({ jobCode: 'JOB-2026-0010', suggestion: 'PASS' })
    const [url, config] = get.mock.calls[0]!
    expect(url).toBe('/screenings')
    expect(config).toEqual({
      baseURL: '/api/screening/v1',
      params: { skip: undefined, limit: undefined, application_id: undefined, job_code: 'JOB-2026-0010', status: undefined, suggestion: 'PASS' },
    })
  })

  it("finds an application's screening and loads its detail", async () => {
    const get = vi
      .spyOn(http, 'get')
      .mockResolvedValueOnce(page([{ id: 7 }]))
      .mockResolvedValueOnce(one({ id: 7, results: [] }))
    await expect(screeningsApi.forApplication(11)).resolves.toEqual({ id: 7, results: [] })
    expect(get.mock.calls[0]![1]).toMatchObject({ params: { application_id: 11, limit: 1 } })
    expect(get.mock.calls[1]![0]).toBe('/screenings/7')
  })

  it('says null when an application has no screening yet', async () => {
    vi.spyOn(http, 'get').mockResolvedValue(page([]))
    await expect(screeningsApi.forApplication(11)).resolves.toBeNull()
  })

  it('re-runs a screening', async () => {
    const post = vi.spyOn(http, 'post').mockResolvedValue(one({ id: 7, status: 'PENDING' }))
    await screeningsApi.rerun(7)
    expect(post).toHaveBeenCalledWith('/screenings/7/rerun', undefined, { baseURL: '/api/screening/v1' })
  })

  it('orders and filters applications by their screening', async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue(page([]))
    await applicationsApi.list({ jobCode: 'JOB-1', order: 'score', suggestion: 'BELOW' })
    await applicationsApi.list({ jobCode: 'JOB-1', order: 'newest' })
    expect(get.mock.calls[0]![1]).toMatchObject({ params: { order: 'score', suggestion: 'BELOW' } })
    expect(get.mock.calls[1]![1]).toMatchObject({ params: { order: undefined, suggestion: undefined } }) // the default is left out
  })
})
