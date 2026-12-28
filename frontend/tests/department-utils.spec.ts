import { describe, expect, it } from 'vitest'

import type { DepartmentOption } from '@/types/department'
import { buildDepartmentTree } from '@/utils/department'

function option(id: number, name: string, parent_id: number | null): DepartmentOption {
  return { id, name, parent_id }
}

describe('buildDepartmentTree', () => {
  it('按 parent_id 组装多级部门树并保持输入顺序', () => {
    const options = [
      option(1, '总公司', null),
      option(2, '研发中心', 1),
      option(3, '后端组', 2),
      option(4, '前端组', 2),
      option(5, '独立公司', null),
    ]

    const tree = buildDepartmentTree(options)

    expect(tree.map((node) => node.name)).toEqual(['总公司', '独立公司'])
    expect(tree[0]?.children.map((node) => node.name)).toEqual(['研发中心'])
    expect(tree[0]?.children[0]?.children.map((node) => node.name)).toEqual(['后端组', '前端组'])
    // 不修改输入数组与对象
    expect(options[0]).toEqual(option(1, '总公司', null))
  })

  it('父级缺失时作为根节点展示', () => {
    const options = [option(2, '研发中心', 1), option(3, '后端组', 2)]

    const tree = buildDepartmentTree(options)

    expect(tree).toHaveLength(1)
    expect(tree[0]?.name).toBe('研发中心')
    expect(tree[0]?.children[0]?.name).toBe('后端组')
  })

  it('防御自引用与循环依赖', () => {
    const options = [option(1, 'A', 1), option(2, 'B', 3), option(3, 'C', 2)]

    const tree = buildDepartmentTree(options)

    expect(tree.map((node) => node.id).sort()).toEqual([1, 2, 3])
    // 无无限递归，且每个节点只出现一次
    const ids: number[] = []
    const walk = (nodes: ReturnType<typeof buildDepartmentTree>) => {
      for (const node of nodes) {
        ids.push(node.id)
        walk(node.children)
      }
    }
    walk(tree)
    expect(ids.sort()).toEqual([1, 2, 3])
  })
})
