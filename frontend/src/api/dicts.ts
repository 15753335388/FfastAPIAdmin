import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type {
  DictItem,
  DictItemCreatePayload,
  DictItemUpdatePayload,
  DictType,
  DictTypeCreatePayload,
  DictTypeQuery,
  DictTypeUpdatePayload,
} from '@/types/dict'

export function listDictTypes(params: DictTypeQuery): Promise<PageResult<DictType>> {
  return request<PageResult<DictType>>({ url: '/dicts', method: 'get', params })
}

export function getDictType(id: number): Promise<DictType> {
  return request<DictType>({ url: `/dicts/${id}`, method: 'get' })
}

export function createDictType(payload: DictTypeCreatePayload): Promise<DictType> {
  return request<DictType>({ url: '/dicts', method: 'post', data: payload })
}

export function updateDictType(id: number, payload: DictTypeUpdatePayload): Promise<DictType> {
  return request<DictType>({ url: `/dicts/${id}`, method: 'patch', data: payload })
}

export function deleteDictType(id: number): Promise<null> {
  return request<null>({ url: `/dicts/${id}`, method: 'delete' })
}

export function createDictItem(typeId: number, payload: DictItemCreatePayload): Promise<DictItem> {
  return request<DictItem>({ url: `/dicts/${typeId}/items`, method: 'post', data: payload })
}

export function updateDictItem(
  typeId: number,
  itemId: number,
  payload: DictItemUpdatePayload,
): Promise<DictItem> {
  return request<DictItem>({
    url: `/dicts/${typeId}/items/${itemId}`,
    method: 'patch',
    data: payload,
  })
}

export function deleteDictItem(typeId: number, itemId: number): Promise<null> {
  return request<null>({ url: `/dicts/${typeId}/items/${itemId}`, method: 'delete' })
}

export function getDictItemsByCode(code: string): Promise<DictItem[]> {
  return request<DictItem[]>({ url: `/dicts/code/${code}`, method: 'get' })
}
