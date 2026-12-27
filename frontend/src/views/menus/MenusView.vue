<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteMenu, listMenus } from '@/api/menus'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { useMenuStore } from '@/stores/menu'
import type { MenuNode, MenuType } from '@/types/menu'
import MenuFormDialog from '@/views/menus/MenuFormDialog.vue'

const auth = useAuthStore()
const menuStore = useMenuStore()

const menus = ref<MenuNode[]>([])
const loading = ref(false)
const formVisible = ref(false)
const editingMenu = ref<MenuNode | null>(null)
const defaultParentId = ref<number | null>(null)
const defaultType = ref<MenuType | null>(null)

const canCreate = computed(() => auth.hasPermission('menu:create'))
const canUpdate = computed(() => auth.hasPermission('menu:update'))
const canDelete = computed(() => auth.hasPermission('menu:delete'))

const typeLabels: Record<MenuType, string> = { dir: '目录', menu: '菜单', button: '按钮' }
const typeTags: Record<MenuType, 'info' | 'primary' | 'success'> = {
  dir: 'info',
  menu: 'primary',
  button: 'success',
}

async function loadMenus(): Promise<void> {
  loading.value = true
  try {
    menus.value = await listMenus()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载菜单树失败'))
  } finally {
    loading.value = false
  }
}

async function refreshCurrentMenus(): Promise<void> {
  try {
    await menuStore.loadMenus()
  } catch (error) {
    ElMessage.warning(getErrorMessage(error, '刷新当前用户菜单失败'))
  }
}

function openCreate(parentId: number | null, parentType: MenuType | null): void {
  editingMenu.value = null
  defaultParentId.value = parentId
  defaultType.value = parentType === 'menu' ? 'button' : parentType === 'dir' ? 'menu' : 'menu'
  formVisible.value = true
}

function openEdit(row: MenuNode): void {
  editingMenu.value = row
  defaultParentId.value = row.parent_id
  defaultType.value = row.type
  formVisible.value = true
}

async function handleSaved(): Promise<void> {
  await loadMenus()
  await refreshCurrentMenus()
}

async function handleDelete(row: MenuNode): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除${typeLabels[row.type]}「${row.name}」吗？存在子节点时无法删除。`,
      '删除菜单',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  try {
    await deleteMenu(row.id)
    ElMessage.success('菜单已删除')
    await loadMenus()
    await refreshCurrentMenus()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadMenus()
})
</script>

<template>
  <div>
    <PageHeader
      title="菜单管理"
      description="维护目录、菜单与按钮，菜单树将驱动侧边栏与前端动态路由。"
    >
      <el-button :icon="Refresh" :loading="loading" @click="loadMenus">刷新</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate(null, null)">
        新建菜单
      </el-button>
    </PageHeader>

    <section class="page-card">
      <el-table
        v-loading="loading"
        :data="menus"
        row-key="id"
        :tree-props="{ children: 'children' }"
        default-expand-all
        stripe
      >
        <el-table-column prop="name" label="菜单名称" min-width="180" />
        <el-table-column label="类型" width="80">
          <template #default="{ row }">
            <el-tag :type="typeTags[row.type as MenuType]" size="small" effect="plain">
              {{ typeLabels[row.type as MenuType] }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="路由路径" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.path || '-' }}</template>
        </el-table-column>
        <el-table-column prop="component" label="组件" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.component || '-' }}</template>
        </el-table-column>
        <el-table-column
          prop="permission_code"
          label="权限码"
          min-width="140"
          show-overflow-tooltip
        >
          <template #default="{ row }">{{ row.permission_code || '-' }}</template>
        </el-table-column>
        <el-table-column prop="icon" label="图标" width="110" show-overflow-tooltip>
          <template #default="{ row }">{{ row.icon || '-' }}</template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="70" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="row.is_enabled ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_enabled ? '启用' : '停用' }}
            </el-tag>
            <el-tag
              v-if="!row.is_visible"
              class="hidden-tag"
              size="small"
              type="warning"
              effect="plain"
            >
              隐藏
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          v-if="canCreate || canUpdate || canDelete"
          label="操作"
          width="230"
          fixed="right"
        >
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="canCreate && row.type !== 'button'"
                link
                type="primary"
                size="small"
                @click="openCreate(row.id, row.type as MenuType)"
              >
                新增子节点
              </el-button>
              <el-button v-if="canUpdate" link type="primary" size="small" @click="openEdit(row)">
                编辑
              </el-button>
              <el-button
                v-if="canDelete"
                link
                type="danger"
                size="small"
                @click="handleDelete(row)"
              >
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </section>

    <MenuFormDialog
      v-model="formVisible"
      :menu="editingMenu"
      :menu-tree="menus"
      :default-parent-id="defaultParentId"
      :default-type="defaultType"
      @success="handleSaved"
    />
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}

.hidden-tag {
  margin-left: 4px;
}
</style>
