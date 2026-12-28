import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import { createConfig, getPublicConfigs, listConfigs } from '@/api/configs'
import { createDictItem, createDictType, getDictItemsByCode, listDictTypes } from '@/api/dicts'

const emptyPage = { items: [], total: 0, page: 1, page_size: 20 }
const config = {
  id: 1,
  key: 'site.name',
  name: '站点名称',
  value: 'FastAPI Admin',
  value_type: 'string',
  group_name: 'site',
  description: null,
  is_builtin: true,
  is_public: true,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}
const dictType = {
  id: 1,
  name: '用户状态',
  code: 'user_status',
  description: null,
  is_enabled: true,
  items: [],
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}
const dictItem = {
  id: 1,
  dict_type_id: 1,
  label: '启用',
  value: '1',
  sort: 0,
  is_enabled: true,
  tag_type: 'success',
  description: null,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

function ok(data: unknown) {
  return { code: 0, message: 'success', data, request_id: null }
}

describe('configs api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('分页查询配置', async () => {
    httpMock.onGet('/configs').reply(200, ok(emptyPage))
    await listConfigs({ page: 1, page_size: 20, keyword: 'site', group_name: 'site' })
    expect(httpMock.history.get[0]?.params).toEqual({
      page: 1,
      page_size: 20,
      keyword: 'site',
      group_name: 'site',
    })
  })

  it('创建配置与读取公开配置', async () => {
    httpMock.onPost('/configs').reply(201, ok(config))
    httpMock.onGet('/configs/public').reply(200, ok({ 'site.name': 'FastAPI Admin' }))

    const created = await createConfig({
      key: 'site.name',
      name: '站点名称',
      value: 'FastAPI Admin',
      value_type: 'string',
      group_name: 'site',
      is_public: true,
    })
    expect(created.id).toBe(1)

    const publicConfigs = await getPublicConfigs()
    expect(publicConfigs['site.name']).toBe('FastAPI Admin')
  })
})

describe('dicts api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('字典类型列表与创建', async () => {
    httpMock.onGet('/dicts').reply(200, ok(emptyPage))
    httpMock.onPost('/dicts').reply(201, ok(dictType))

    await listDictTypes({ page: 1, page_size: 20, keyword: 'user', is_enabled: true })
    expect(httpMock.history.get[0]?.params).toEqual({
      page: 1,
      page_size: 20,
      keyword: 'user',
      is_enabled: true,
    })

    const created = await createDictType({ name: '用户状态', code: 'user_status' })
    expect(created.code).toBe('user_status')
  })

  it('创建字典项与按编码读取', async () => {
    httpMock.onPost('/dicts/1/items').reply(201, ok(dictItem))
    httpMock.onGet('/dicts/code/user_status').reply(200, ok([dictItem]))

    const created = await createDictItem(1, { label: '启用', value: '1', tag_type: 'success' })
    expect(created.label).toBe('启用')

    const items = await getDictItemsByCode('user_status')
    expect(items[0]?.value).toBe('1')
  })
})
