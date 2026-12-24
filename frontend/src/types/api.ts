export interface ApiResponse<T> {
  code: number
  message: string
  data: T
  request_id: string | null
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface PageQuery {
  page?: number
  page_size?: number
}
