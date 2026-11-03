export const JD_EXTENSIONS = ['.pdf', '.doc', '.docx']
export const JD_MAX_BYTES = 5 * 1024 * 1024

/** A reason the file can't be uploaded, or null. Mirrors the server's rules. */
export function checkJdFile(file: { name: string; size: number }): string | null {
  const name = file.name.toLowerCase()
  if (!JD_EXTENSIONS.some((extension) => name.endsWith(extension))) return 'Choose a PDF, DOC or DOCX file.'
  if (file.size === 0) return 'That file is empty.'
  if (file.size > JD_MAX_BYTES) return 'The file is larger than 5 MB.'
  return null
}
