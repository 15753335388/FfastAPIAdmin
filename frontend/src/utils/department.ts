import type { DepartmentOption } from '@/types/department'

export interface DepartmentTreeNode extends DepartmentOption {
  children: DepartmentTreeNode[]
}

/**
 * 把后端返回的扁平部门选项组装成树。
 * - 保持输入顺序（后端已按 sort、id 排序）；
 * - 父级缺失（如父部门已停用未返回）时作为根节点展示；
 * - 防御自引用与环，成环节点按根节点处理，避免递归渲染死循环。
 */
export function buildDepartmentTree(options: DepartmentOption[]): DepartmentTreeNode[] {
  const nodes = new Map<number, DepartmentTreeNode>()
  const parentById = new Map<number, number | null>()
  const ordered: DepartmentTreeNode[] = []

  for (const option of options) {
    if (nodes.has(option.id)) continue
    const node: DepartmentTreeNode = { ...option, children: [] }
    nodes.set(option.id, node)
    parentById.set(option.id, option.parent_id)
    ordered.push(node)
  }

  const hasCycle = (nodeId: number, parentId: number): boolean => {
    let current: number | null = parentId
    const visited = new Set<number>()
    while (current !== null) {
      if (current === nodeId || visited.has(current)) return true
      visited.add(current)
      current = parentById.get(current) ?? null
    }
    return false
  }

  const roots: DepartmentTreeNode[] = []
  for (const node of ordered) {
    const parentId = node.parent_id
    if (
      parentId !== null &&
      parentId !== node.id &&
      nodes.has(parentId) &&
      !hasCycle(node.id, parentId)
    ) {
      nodes.get(parentId)!.children.push(node)
    } else {
      roots.push(node)
    }
  }
  return roots
}
