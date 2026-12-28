<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Download, Plus, Refresh, Search, Upload } from '@element-plus/icons-vue'

import { listDepartmentOptions } from '@/api/departments'
import { listRoleOptions } from '@/api/roles'
import { getErrorMessage } from '@/api/client'
import { deleteUser, exportUsers, forceLogoutUser, listUsers } from '@/api/users'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { DepartmentOption } from '@/types/department'
import type { RoleBrief } from '@/types/role'
import type { User, UserExportQuery, UserQuery } from '@/types/user'
import { formatDateTime } from '@/utils/datetime'
import { saveBlob } from '@/utils/file'
import ResetPasswordDialog from '@/views/users/ResetPasswordDialog.vue'
import UserFormDialog from '@/views/users/UserFormDialog.vue'
import UserImportDialog from '@/views/users/UserImportDialog.vue'

const auth = useAuthStore()

const users = ref<User[]>([])
const total = ref(0)
const loading = ref(false)
const exporting = ref(false)
const keyword = ref('')
const statusFilter = ref<'all' | 'enabled' | 'disabled'>('all')
const pagination = reactive({ page: 1, pageSize: 20 })

const importVisible = ref(false)

const formVisible = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const formUser = ref<User | null>(null)

const resetVisible = ref(false)
const resetUser = ref<User | null>(null)

const roleOptions = ref<RoleBrief[]>([])
const departmentOptions = ref<DepartmentOption[]>([])
const rolesLoaded = ref(false)
const rolesAvailable = ref(false)

const canCreate = computed(() => auth.hasPermission('user:create'))
const canUpdate = computed(() => auth.hasPermission('user:update'))
const canDelete = computed(() => auth.hasPermission('user:delete'))
const canReset = computed(() => auth.hasPermission('user:reset_password'))
const canForceLogout = computed(() => auth.hasPermission('user:force_logout'))
const canExport = computed(() => auth.hasPermission('user:export'))
const canImport = computed(() => auth.hasPermission('user:import'))

/** 列表与导出共用的筛选条件，保证导出范围与当前查询一致。 */
function buildFilterQuery(): UserExportQuery {
  const query: UserExportQuery = {}
  const kw = keyword.value.trim()
  if (kw) query.keyword = kw
  if (statusFilter.value !== 'all') {
    query.is_active = statusFilter.value === 'enabled'
  }
  return query
}

async function loadUsers(): Promise<void> {
  loading.value = true
  try {
    const query: UserQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
      ...buildFilterQuery(),
    }

    const page = await listUsers(query)
    users.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载用户列表失败'))
  } finally {
    loading.value = false
  }
}

async function handleExport(): Promise<void> {
  if (exporting.value) return
  exporting.value = true
  try {
    const { blob, filename } = await exportUsers(buildFilterQuery())
    saveBlob(blob, filename)
    ElMessage.success('导出成功')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '导出用户失败'))
  } finally {
    exporting.value = false
  }
}

async function handleImportSuccess(): Promise<void> {
  pagination.page = 1
  await loadUsers()
}

function handleSearch(): void {
  pagination.page = 1
  void loadUsers()
}

function handleResetSearch(): void {
  keyword.value = ''
  statusFilter.value = 'all'
  pagination.page = 1
  void loadUsers()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadUsers()
}

function handleCurrentChange(): void {
  void loadUsers()
}

/** 角色下拉需要 role:list 权限；失败时仍允许打开表单，但明确提示并保持原角色不变。 */
async function ensureRoleOptions(): Promise<void> {
  if (!auth.hasPermission('role:list')) {
    roleOptions.value = []
    rolesAvailable.value = false
    return
  }

  if (rolesLoaded.value) {
    rolesAvailable.value = true
    return
  }

  try {
    const roles = await listRoleOptions()
    roleOptions.value = roles.map((role) => ({ id: role.id, name: role.name, code: role.code }))
    rolesLoaded.value = true
    rolesAvailable.value = true
  } catch (error) {
    rolesAvailable.value = false
    ElMessage.warning(getErrorMessage(error, '无法加载角色列表，可稍后重试'))
  }
}

async function ensureDepartmentOptions(): Promise<void> {
  try {
    departmentOptions.value = await listDepartmentOptions()
  } catch (error) {
    departmentOptions.value = []
    ElMessage.warning(getErrorMessage(error, '无法加载部门列表，可稍后重试'))
  }
}

async function openCreate(): Promise<void> {
  formMode.value = 'create'
  formUser.value = null
  await Promise.all([ensureRoleOptions(), ensureDepartmentOptions()])
  formVisible.value = true
}

async function openEdit(user: User): Promise<void> {
  formMode.value = 'edit'
  formUser.value = user
  await Promise.all([ensureRoleOptions(), ensureDepartmentOptions()])
  formVisible.value = true
}

function openReset(user: User): void {
  resetUser.value = user
  resetVisible.value = true
}

async function handleFormSaved(): Promise<void> {
  const editedId = formUser.value?.id
  await loadUsers()
  if (editedId && editedId === auth.user?.id) {
    try {
      await auth.fetchMe()
    } catch (error) {
      ElMessage.error(getErrorMessage(error, '刷新当前账号信息失败'))
    }
  }
}

function canManageTarget(user: User): boolean {
  return auth.isSuperuser || !user.is_superuser
}

async function handleForceLogout(user: User): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定强制用户「${user.username}」下线吗？该账号所有已登录会话将立即失效。`,
      '强制下线',
      {
        type: 'warning',
        confirmButtonText: '确认下线',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  try {
    await forceLogoutUser(user.id)
    ElMessage.success('用户已强制下线')
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

async function handleDelete(user: User): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除用户「${user.username}」吗？删除后无法恢复，且该账号将立即无法访问系统。`,
      '删除用户',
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
    await deleteUser(user.id)
    ElMessage.success('用户已删除')
    if (users.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadUsers()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadUsers()
})
</script>

<template>
  <div>
    <PageHeader title="用户管理" description="维护后台账号、角色绑定与启用状态。">
      <el-button :icon="Refresh" :loading="loading" @click="loadUsers">刷新</el-button>
      <el-button v-if="canExport" :icon="Download" :loading="exporting" @click="handleExport">
        导出
      </el-button>
      <el-button v-if="canImport" :icon="Upload" @click="importVisible = true">导入</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate">
        新建用户
      </el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索用户名或昵称"
          clearable
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
        />
        <el-select v-model="statusFilter">
          <el-option label="全部状态" value="all" />
          <el-option label="已启用" value="enabled" />
          <el-option label="已停用" value="disabled" />
        </el-select>
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleResetSearch">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="users" row-key="id" stripe>
        <el-table-column prop="username" label="用户名" min-width="140">
          <template #default="{ row }">
            <div class="user-cell">
              <span class="user-cell__avatar">{{
                (row.nickname || row.username).slice(0, 1)
              }}</span>
              <div>
                <p class="user-cell__name">{{ row.username }}</p>
                <p v-if="row.nickname" class="user-cell__sub">{{ row.nickname }}</p>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column prop="email" label="邮箱" min-width="180">
          <template #default="{ row }">{{ row.email || '-' }}</template>
        </el-table-column>

        <el-table-column label="部门" min-width="130">
          <template #default="{ row }">
            {{ row.department?.name || '-' }}
          </template>
        </el-table-column>

        <el-table-column label="角色" min-width="190">
          <template #default="{ row }">
            <div v-if="row.roles.length" class="tag-list">
              <el-tag v-for="role in row.roles" :key="role.id" size="small" effect="plain">
                {{ role.name }}
              </el-tag>
            </div>
            <span v-else class="muted-text">未分配</span>
          </template>
        </el-table-column>

        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="身份" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.is_superuser" type="primary" size="small" effect="dark">
              超级管理员
            </el-tag>
            <span v-else class="muted-text">普通账号</span>
          </template>
        </el-table-column>

        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>

        <el-table-column
          v-if="canUpdate || canReset || canForceLogout || canDelete"
          label="操作"
          width="280"
          fixed="right"
        >
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="canUpdate"
                link
                type="primary"
                size="small"
                :disabled="!canManageTarget(row)"
                @click="openEdit(row)"
              >
                编辑
              </el-button>
              <el-button
                v-if="canReset"
                link
                type="warning"
                size="small"
                :disabled="!canManageTarget(row)"
                @click="openReset(row)"
              >
                重置密码
              </el-button>
              <el-button
                v-if="canForceLogout"
                link
                type="warning"
                size="small"
                :disabled="!canManageTarget(row)"
                @click="handleForceLogout(row)"
              >
                强制下线
              </el-button>
              <el-button
                v-if="canDelete"
                link
                type="danger"
                size="small"
                :disabled="row.id === auth.user?.id || !canManageTarget(row)"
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

    <UserFormDialog
      v-model="formVisible"
      :mode="formMode"
      :user="formUser"
      :roles="roleOptions"
      :roles-available="rolesAvailable"
      :departments="departmentOptions"
      @success="handleFormSaved"
    />

    <ResetPasswordDialog v-model="resetVisible" :user="resetUser" />

    <UserImportDialog v-model="importVisible" @success="handleImportSuccess" />
  </div>
</template>

<style scoped>
.user-cell {
  display: flex;
  gap: 10px;
  align-items: center;
}

.user-cell__avatar {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 32px;
  height: 32px;
  font-size: 12px;
  font-weight: 600;
  color: #2563eb;
  text-transform: uppercase;
  background: #eff6ff;
  border-radius: 50%;
}

.user-cell__name {
  font-weight: 500;
  line-height: 1.35;
}

.user-cell__sub {
  font-size: 12px;
  line-height: 1.35;
  color: var(--app-text-secondary);
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
</style>
