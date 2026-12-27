import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import {
  createDepartment,
  listDepartmentOptions,
  listDepartments,
  updateDepartment,
} from '@/api/departments'
import { DATA_SCOPE_OPTIONS, dataScopeLabel } from '@/utils/data-scope'

const department = {
  id: 1,
  parent_id: null,
  name: '总公司',
  code: 'hq',
  sort: 0,
  leader: null,
  phone: null,
  is_enabled: true,
  description: null,
  children: [],
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

function ok(data: unknown) {
  return { code: 0, message: 'success', data, request_id: null }
}

describe('departments api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('获取部门树与扁平选项', async () => {
    httpMock.onGet('/departments').reply(200, ok([department]))
    httpMock
      .onGet('/departments/options')
      .reply(200, ok([{ id: 1, name: '总公司', parent_id: null }]))

    const tree = await listDepartments()
    expect(tree[0]?.code).toBe('hq')

    const options = await listDepartmentOptions()
    expect(options[0]?.name).toBe('总公司')
  })

  it('创建与更新部门', async () => {
    httpMock.onPost('/departments').reply(201, ok(department))
    httpMock.onPatch('/departments/1').reply(200, ok({ ...department, name: '集团' }))

    const created = await createDepartment({ name: '总公司', code: 'hq' })
    expect(created.id).toBe(1)

    const updated = await updateDepartment(1, { name: '集团', parent_id: null })
    expect(updated.name).toBe('集团')
    expect(httpMock.history.patch[0]?.data).toBe(JSON.stringify({ name: '集团', parent_id: null }))
  })

  it('数据权限选项与中文标签', () => {
    expect(DATA_SCOPE_OPTIONS.map((item) => item.value)).toEqual([
      'all',
      'dept',
      'dept_and_children',
      'self',
    ])
    expect(dataScopeLabel('dept_and_children')).toBe('本部门及下级数据')
    expect(dataScopeLabel('unknown')).toBe('unknown')
  })
})
