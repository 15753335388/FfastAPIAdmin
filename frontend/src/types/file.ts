import type { PageQuery } from '@/types/api'

export interface FileItem {
  id: number
  original_name: string
  content_type: string
  size: number
  sha256: string
  uploader_id: number | null
  biz_type: string
  previewable: boolean
  created_at: string
  updated_at: string
}

export interface FileQuery extends PageQuery {
  keyword?: string
  content_type?: string
  biz_type?: string
  created_from?: string
  created_to?: string
}

export interface UploadOptions {
  max_size_bytes: number
  max_size_mb: number
  allowed_extensions: string[]
  inline_extensions: string[]
}

export interface UploadFileOptions {
  bizType?: string
  onProgress?: (percent: number) => void
}
