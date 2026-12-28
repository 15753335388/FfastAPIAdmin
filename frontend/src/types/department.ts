export interface DepartmentBrief {
  id: number
  name: string
}

export interface Department {
  id: number
  parent_id: number | null
  name: string
  code: string
  sort: number
  leader: string | null
  phone: string | null
  is_enabled: boolean
  description: string | null
  children: Department[]
  created_at: string
  updated_at: string
}

export interface DepartmentOption {
  id: number
  name: string
  parent_id: number | null
}

export interface DepartmentCreatePayload {
  parent_id?: number | null
  name: string
  code: string
  sort?: number
  leader?: string | null
  phone?: string | null
  is_enabled?: boolean
  description?: string | null
}

export interface DepartmentUpdatePayload {
  parent_id?: number | null
  name?: string
  code?: string
  sort?: number
  leader?: string | null
  phone?: string | null
  is_enabled?: boolean
  description?: string | null
}
