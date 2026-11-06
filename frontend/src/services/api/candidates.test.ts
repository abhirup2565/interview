import { applicationsApi, candidatesApi } from '@/services/api/candidates'
import { http } from '@/services/api/client'
import { inboundEmailsApi } from '@/services/api/inboundEmails'

const page = (data: unknown[]) => ({ data: { data, total_records: data.length } })

describe('candidate, application and mail APIs', () => {
  afterEach(() => vi.restoreAllMocks())

  it('lists candidates with search, leaving empty filters out', async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue(page([{ id: 1 }]))
    await expect(candidatesApi.list({ skip: 0, limit: 25, search: '' })).resolves.toEqual({ items: [{ id: 1 }], total: 1 })
    expect(get).toHaveBeenCalledWith('/candidates', { params: { skip: 0, limit: 25, search: undefined } })
  })

  it("filters applications by job code", async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue(page([]))
    await applicationsApi.list({ jobCode: 'JOB-2026-0011', limit: 10 })
    expect(get.mock.calls[0]![1]).toEqual({
      params: { skip: undefined, limit: 10, search: undefined, job_code: 'JOB-2026-0011', status: undefined },
    })
  })

  it('downloads a resume under the name the candidate sent', async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue({
      data: new Blob(['%PDF']),
      headers: { 'content-disposition': "attachment; filename*=UTF-8''Asha%20Rao%20CV.pdf" },
    })
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)

    await expect(applicationsApi.downloadCv(4)).resolves.toBe('Asha Rao CV.pdf')
    expect(get).toHaveBeenCalledWith('/applications/4/cv', { responseType: 'blob' })
  })

  it('reads mails from the Notification service, through the same client (same token)', async () => {
    const get = vi.spyOn(http, 'get').mockResolvedValue(page([]))
    await inboundEmailsApi.list({ status: 'REJECTED' })
    const [url, config] = get.mock.calls[0]!
    expect(url).toBe('/inbound-emails')
    expect(config).toMatchObject({ baseURL: '/api/notification/v1', params: { status: 'REJECTED' } })
  })
})
