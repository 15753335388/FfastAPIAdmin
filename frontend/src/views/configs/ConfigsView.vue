<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteConfig, listConfigs } from '@/api/configs'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { ConfigQuery, SystemConfig } from '@/types/config'
import { formatDateTime } from '@/utils/datetime'
import ConfigFormDialog from '@/views/configs/ConfigFormDialog.vue'

const auth = useAuthStore()

const configs = ref<SystemConfig[]>([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const groupFilter = ref('')
const pagination = reactive({ page: 1, pageSize: 20 })

const formVisible = ref(false)
const editingConfig = ref<SystemConfig | null>(null)

const canCreate = computed(() => auth.hasPermission('config:create'))
const canUpdate = computed(() => auth.hasPermission('config:update'))
const canDelete = computed(() => auth.hasPermission('config:delete'))

async function loadConfigs(): Promise<void> {
  loading.value = true
  try {
    const query: ConfigQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    const kw = keyword.value.trim()
    if (kw) query.keyword = kw
    const group = groupFilter.value.trim()
    if (group) query.group_name = group

    const page = await listConfigs(query)
    configs.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载配置列表失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadConfigs()
}

function handleReset(): void {
  keyword.value = ''
  groupFilter.value = ''
  pagination.page = 1
  void loadConfigs()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadConfigs()
}

function openCreate(): void {
  editingConfig.value = null
  formVisible.value = true
}

function openEdit(row: SystemConfig): void {
  editingConfig.value = row
  formVisible.value = true
}

async function handleDelete(row: SystemConfig): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除配置「${row.key}」吗？删除后依赖该配置的功能可能受影响。`,
      '删除配置',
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
    await deleteConfig(row.id)
    ElMessage.success('配置已删除')
    if (configs.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadConfigs()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

function displayValue(row: SystemConfig): string {
  if (row.value_type === 'json') {
    try {
      return JSON.stringify(JSON.parse(row.value))
    } catch {
      return row.value
    }
  }
  return row.value
}

onMounted(() => {
  void loadConfigs()
})
</script>

<template>
  <div>
    <PageHeader
      title="系统配置"
      description="集中维护运行参数，支持字符串、数字、布尔值、JSON 与公开配置。"
    >
      <el-button :icon="Refresh" :loading="loading" @click="loadConfigs">刷新</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate"
        >新建配置</el-button
      >
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索配置键或名称"
          clearable
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
        />
        <el-input v-model="groupFilter" placeholder="分组" clearable @keyup.enter="handleSearch" />
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleReset">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="configs" row-key="id" stripe>
        <el-table-column prop="key" label="配置键" min-width="180" show-overflow-tooltip />
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column label="配置值" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ displayValue(row) }}</template>
        </el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.value_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="group_name" label="分组" width="110" show-overflow-tooltip />
        <el-table-column label="公开" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.is_public" type="success" size="small" effect="plain">公开</el-tag>
            <span v-else class="muted-text">否</span>
          </template>
        </el-table-column>
        <el-table-column label="内置" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.is_builtin" type="warning" size="small" effect="plain">内置</el-tag>
            <span v-else class="muted-text">否</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canUpdate || canDelete" label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button v-if="canUpdate" link type="primary" size="small" @click="openEdit(row)">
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
          @current-change="loadConfigs"
        />
      </div>
    </section>

    <ConfigFormDialog v-model="formVisible" :config="editingConfig" @success="loadConfigs" />
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
</style>
