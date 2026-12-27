<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteDepartment, listDepartmentOptions, listDepartments } from '@/api/departments'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { Department, DepartmentOption } from '@/types/department'
import DepartmentFormDialog from '@/views/departments/DepartmentFormDialog.vue'

const auth = useAuthStore()

const departments = ref<Department[]>([])
const loading = ref(false)
const formVisible = ref(false)
const editingDepartment = ref<Department | null>(null)
const defaultParentId = ref<number | null>(null)
const parentOptions = ref<DepartmentOption[]>([])

const canCreate = computed(() => auth.hasPermission('department:create'))
const canUpdate = computed(() => auth.hasPermission('department:update'))
const canDelete = computed(() => auth.hasPermission('department:delete'))

async function loadDepartments(): Promise<void> {
  loading.value = true
  try {
    departments.value = await listDepartments()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载部门树失败'))
  } finally {
    loading.value = false
  }
}

async function loadOptions(): Promise<void> {
  try {
    parentOptions.value = await listDepartmentOptions()
  } catch (error) {
    parentOptions.value = []
    ElMessage.warning(getErrorMessage(error, '无法加载上级部门选项'))
  }
}

async function openCreate(parentId: number | null = null): Promise<void> {
  editingDepartment.value = null
  defaultParentId.value = parentId
  await loadOptions()
  formVisible.value = true
}

async function openEdit(row: Department): Promise<void> {
  editingDepartment.value = row
  defaultParentId.value = row.parent_id
  await loadOptions()
  formVisible.value = true
}

async function handleDelete(row: Department): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除部门「${row.name}」吗？存在下级部门或部门下存在用户时无法删除。`,
      '删除部门',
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
    await deleteDepartment(row.id)
    ElMessage.success('部门已删除')
    await loadDepartments()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadDepartments()
})
</script>

<template>
  <div>
    <PageHeader
      title="组织架构"
      description="维护部门树与上下级关系，用户归属部门后可用于数据权限控制。"
    >
      <el-button :icon="Refresh" :loading="loading" @click="loadDepartments">刷新</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate(null)">
        新建顶级部门
      </el-button>
    </PageHeader>

    <section class="page-card">
      <el-table
        v-loading="loading"
        :data="departments"
        row-key="id"
        :tree-props="{ children: 'children' }"
        default-expand-all
        stripe
      >
        <el-table-column prop="name" label="部门名称" min-width="200" />
        <el-table-column prop="code" label="部门编码" min-width="140" />
        <el-table-column prop="leader" label="负责人" width="110">
          <template #default="{ row }">{{ row.leader || '-' }}</template>
        </el-table-column>
        <el-table-column prop="phone" label="联系电话" width="140">
          <template #default="{ row }">{{ row.phone || '-' }}</template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="80" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_enabled ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_enabled ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          v-if="canCreate || canUpdate || canDelete"
          label="操作"
          width="220"
          fixed="right"
        >
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="canCreate"
                link
                type="primary"
                size="small"
                @click="openCreate(row.id)"
              >
                新增子部门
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

    <DepartmentFormDialog
      v-model="formVisible"
      :department="editingDepartment"
      :default-parent-id="defaultParentId"
      :parent-options="parentOptions"
      @success="loadDepartments"
    />
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
</style>
