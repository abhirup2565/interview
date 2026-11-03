import { http } from '@/services/api/client'
import { filenameFromDisposition, jobsApi } from '@/services/api/jobs'

describe('jobs api', () => {
  afterEach(() => vi.restoreAllMocks())

  it('reads the file name from Content-Disposition', () => {
    expect(filenameFromDisposition("attachment; filename*=UTF-8''v1_My%20JD.pdf", 'x')).toBe('v1_My JD.pdf')
    expect(filenameFromDisposition('attachment; filename="plain.docx"', 'x')).toBe('plain.docx')
    expect(filenameFromDisposition(undefined, 'fallback')).toBe('fallback')
  })

  it('uploads the JD as multipart form data and reports progress', async () => {
    const post = vi.spyOn(http, 'post').mockImplementation(async (_url, _body, config) => {
      config?.onUploadProgress?.({ loaded: 50, total: 100 } as never)
      return { data: { data: { id: 7 } } }
    })
    const progress = vi.fn()
    const file = new File(['%PDF'], 'jd.pdf', { type: 'application/pdf' })

    await expect(jobsApi.uploadJd(7, file, progress)).resolves.toEqual({ id: 7 })
    const [url, body, config] = post.mock.calls[0]!
    expect(url).toBe('/jobs/7/jd')
    expect(body).toBeInstanceOf(FormData)
    expect((body as FormData).get('file')).toBe(file)
    // The JSON default is cleared so the browser sets the multipart boundary.
    expect(config?.headers).toEqual({ 'Content-Type': undefined })
    expect(progress).toHaveBeenCalledWith(50)
  })

  it('downloads the JD with the server file name', async () => {
    vi.spyOn(http, 'get').mockResolvedValue({
      data: new Blob(['%PDF']),
      headers: { 'content-disposition': "attachment; filename*=UTF-8''v2_jd.pdf" },
    })
    const createUrl = vi.fn(() => 'blob:x')
    const revokeUrl = vi.fn()
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revokeUrl })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)

    await expect(jobsApi.downloadJd(3)).resolves.toBe('v2_jd.pdf')
    expect(http.get).toHaveBeenCalledWith('/jobs/3/jd', { responseType: 'blob' })
    expect(click).toHaveBeenCalled()
    expect(revokeUrl).toHaveBeenCalledWith('blob:x')
  })
})
