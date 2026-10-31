/** Every backend response has this shape. `total_records` is only sent for lists. */
export interface ApiResponse<T> {
  status_code: number
  message: string
  data: T | null
  total_records?: number
}

export interface ListResult<T> {
  items: T[]
  total: number
}

/** Field-level errors the backend returns for 422 validation failures. */
export interface FieldError {
  field: string
  message: string
}

/** Audit fields the backend returns with every record. */
export interface Audit {
  created_by: string | null
  created_at: string
  modified_by: string | null
  modified_at: string | null
}
