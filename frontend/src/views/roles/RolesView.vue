<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { listPermissions } from '@/api/permissions'
import { deleteRole, listRoles } from '@/api/roles'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { Permission } from '@/types/permission'
import type { Role, RoleQuery } from '@/types/role'
import { dataScopeLabel } from '@/utils/data-scope'
import { formatDateTime } from '@/utils/datetime'
import RoleFormDialog from '@/views/roles/RoleFormDialog.vue'

const auth = useAuthStore()

const roles = ref<Role[]>([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const pagination = reactive({ page: 1, pageSize: 20 })

const formVisible = ref(false)
const editingRole = ref<Role | null>(null)

const permissions = ref<Permission[]>([])
const permissionsLoaded = ref(false)
const permissionsAvailable = ref(false)

const canCreate = computed(() => auth.hasPermission('role:create'))
const canUpdate = computed(() => auth.hasPermission('role:update'))
const canDelete = computed(() => auth.hasPermission('role:delete'))

async function loadRoles(): Promise<void> {
  loading.value = true
  try {
    const query: RoleQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    const kw = keyword.value.trim()
    if (kw) query.keyword = kw

    const page = await listRoles(query)
    roles.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载角色列表失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadRoles()
}

function handleResetSearch(): void {
  keyword.value = ''
  pagination.page = 1
  void loadRoles()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadRoles()
}

function handleCurrentChange(): void {
  void loadRoles()
}

/** 权限多选依赖 permission:list；拿不到时仍可创建/编辑角色基本信息，但不会改动权限集合。 */
async function ensurePermissionOptions(): Promise<void> {
  if (!auth.hasPermission('permission:list')) {
    permissions.value = []
    permissionsAvailable.value = false
    return
  }

  if (permissionsLoaded.value) {
    permissionsAvailable.value = true
    return
  }

  try {
    permissions.value = await listPermissions()
    permissionsLoaded.value = true
    permissionsAvailable.value = true
  } catch (error) {
    permissionsAvailable.value = false
    ElMessage.warning(getErrorMessage(error, '无法加载权限列表，可稍后重试'))
  }
}

async function openCreate(): Promise<void> {
  editingRole.value = null
  await ensurePermissionOptions()
  formVisible.value = true
}

async function openEdit(role: Role): Promise<void> {
  editingRole.value = role
  await ensurePermissionOptions()
  formVisible.value = true
}

function canEditRole(role: Role): boolean {
  // 内置角色仅超级管理员可修改，且编码不可变更
  return !role.is_builtin || auth.isSuperuser
}

async function handleFormSaved(): Promise<void> {
  const affectedSelf =
    !!editingRole.value && auth.user?.roles.some((role) => role.id === editingRole.value?.id)
  await loadRoles()
  if (affectedSelf) {
    // 当前账号绑定的角色权限可能发生变化，重新加载用户以刷新菜单与按钮
    try {
      await auth.fetchMe()
    } catch (error) {
      ElMessage.error(getErrorMessage(error, '刷新当前账号权限失败'))
    }
  }
}

async function handleDelete(role: Role): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除角色「${role.name}」吗？已分配给用户的角色需要先解除分配。`,
      '删除角色',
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
    await deleteRole(role.id)
    ElMessage.success('角色已删除')
    if (roles.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadRoles()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadRoles()
})
</script>

<template>
  <div>
    <PageHeader title="角色管理" description="角色是一组权限的集合，用户通过绑定角色获得能力。">
      <el-button :icon="Refresh" :loading="loading" @click="loadRoles">刷新</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate">
        新建角色
      </el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索角色名称或编码"
          clearable
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
        />
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleResetSearch">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="roles" row-key="id" stripe>
        <el-table-column label="角色" min-width="180">
          <template #default="{ row }">
            <p class="role-name">
              {{ row.name }}
              <el-tag v-if="row.is_builtin" size="small" type="warning" effect="plain">
                内置
              </el-tag>
            </p>
            <code class="role-code">{{ row.code }}</code>
          </template>
        </el-table-column>

        <el-table-column prop="description" label="描述" min-width="200">
          <template #default="{ row }">
            <span v-if="row.description">{{ row.description }}</span>
            <span v-else class="muted-text">—</span>
          </template>
        </el-table-column>

        <el-table-column label="权限" min-width="220">
          <template #default="{ row }">
            <div v-if="row.permissions.length" class="tag-list">
              <el-tag
                v-for="permission in row.permissions.slice(0, 3)"
                :key="permission.id"
                size="small"
                effect="plain"
              >
                {{ permission.name }}
              </el-tag>
              <el-tag v-if="row.permissions.length > 3" size="small" type="info" effect="plain">
                +{{ row.permissions.length - 3 }}
              </el-tag>
            </div>
            <span v-else class="muted-text">未分配权限</span>
          </template>
        </el-table-column>

        <el-table-column label="数据权限" width="150">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ dataScopeLabel(row.data_scope) }}</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>

        <el-table-column v-if="canUpdate || canDelete" label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="canUpdate"
                link
                type="primary"
                size="small"
                :disabled="!canEditRole(row)"
                @click="openEdit(row)"
              >
                编辑
              </el-button>
              <el-button
                v-if="canDelete"
                link
                type="danger"
                size="small"
                :disabled="row.is_builtin"
                @click="handleDelete(row)"
              >
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-bar">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @size-change="handleSizeChange"
          @current-change="handleCurrentChange"
        />
      </div>
    </section>

    <RoleFormDialog
      v-model="formVisible"
      :role="editingRole"
      :permissions="permissions"
      :permissions-available="permissionsAvailable"
      @success="handleFormSaved"
    />
  </div>
</template>

<style scoped>
.role-name {
  display: flex;
  gap: 6px;
  align-items: center;
  font-weight: 500;
}

.role-code {
  font-size: 12px;
  color: var(--app-text-secondary);
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.table-actions {
  display: flex;
  gap: 4px;
}
</style>
