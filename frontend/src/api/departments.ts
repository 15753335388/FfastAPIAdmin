import { request } from '@/api/client'
import type {
  Department,
  DepartmentCreatePayload,
  DepartmentOption,
  DepartmentUpdatePayload,
} from '@/types/department'

export function listDepartments(): Promise<Department[]> {
  return request<Department[]>({ url: '/departments', method: 'get' })
}

export function listDepartmentOptions(): Promise<DepartmentOption[]> {
  return request<DepartmentOption[]>({ url: '/departments/options', method: 'get' })
}

export function getDepartment(id: number): Promise<Department> {
  return request<Department>({ url: `/departments/${id}`, method: 'get' })
}

export function createDepartment(payload: DepartmentCreatePayload): Promise<Department> {
  return request<Department>({ url: '/departments', method: 'post', data: payload })
}

export function updateDepartment(
  id: number,
  payload: DepartmentUpdatePayload,
): Promise<Department> {
  return request<Department>({ url: `/departments/${id}`, method: 'patch', data: payload })
}

export function deleteDepartment(id: number): Promise<null> {
  return request<null>({ url: `/departments/${id}`, method: 'delete' })
}
