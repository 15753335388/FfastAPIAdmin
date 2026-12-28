<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteDictType, listDictTypes } from '@/api/dicts'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { DictType, DictTypeQuery } from '@/types/dict'
import { formatDateTime } from '@/utils/datetime'
import DictItemsDrawer from '@/views/dicts/DictItemsDrawer.vue'
import DictTypeFormDialog from '@/views/dicts/DictTypeFormDialog.vue'

const auth = useAuthStore()

const dictTypes = ref<DictType[]>([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const statusFilter = ref<'all' | 'enabled' | 'disabled'>('all')
const pagination = reactive({ page: 1, pageSize: 20 })

const formVisible = ref(false)
const editingType = ref<DictType | null>(null)
const drawerVisible = ref(false)
const drawerTypeId = ref<number | null>(null)

const canCreate = computed(() => auth.hasPermission('dict:create'))
const canUpdate = computed(() => auth.hasPermission('dict:update'))
const canDelete = computed(() => auth.hasPermission('dict:delete'))
const canRead = computed(() => auth.hasPermission('dict:read'))

async function loadDictTypes(): Promise<void> {
  loading.value = true
  try {
    const query: DictTypeQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    const kw = keyword.value.trim()
    if (kw) query.keyword = kw
    if (statusFilter.value !== 'all') query.is_enabled = statusFilter.value === 'enabled'

    const page = await listDictTypes(query)
    dictTypes.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载字典列表失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadDictTypes()
}

function handleReset(): void {
  keyword.value = ''
  statusFilter.value = 'all'
  pagination.page = 1
  void loadDictTypes()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadDictTypes()
}

function openCreate(): void {
  editingType.value = null
  formVisible.value = true
}

function openEdit(row: DictType): void {
  editingType.value = row
  formVisible.value = true
}

function openItems(row: DictType): void {
  drawerTypeId.value = row.id
  drawerVisible.value = true
}

async function handleDelete(row: DictType): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除字典类型「${row.name}（${row.code}）」吗？其下所有字典项也会被删除。`,
      '删除字典类型',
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
    await deleteDictType(row.id)
    ElMessage.success('字典类型已删除')
    if (dictTypes.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadDictTypes()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadDictTypes()
})
</script>

<template>
  <div>
    <PageHeader
      title="数据字典"
      description="维护业务枚举与下拉选项，前端可通过字典编码获取启用项。"
    >
      <el-button :icon="Refresh" :loading="loading" @click="loadDictTypes">刷新</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate">
        新建字典类型
      </el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索字典名称或编码"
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
        <el-button @click="handleReset">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="dictTypes" row-key="id" stripe>
        <el-table-column prop="name" label="字典名称" min-width="150" show-overflow-tooltip />
        <el-table-column prop="code" label="字典编码" min-width="160" show-overflow-tooltip />
        <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_enabled ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_enabled ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="字典项" width="90">
          <template #default="{ row }">{{ row.items.length }}</template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column
          v-if="canRead || canUpdate || canDelete"
          label="操作"
          width="220"
          fixed="right"
        >
          <template #default="{ row }">
            <div class="table-actions">
              <el-button v-if="canRead" link type="primary" size="small" @click="openItems(row)">
                字典项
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

      <div class="pagination-bar">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @size-change="handleSizeChange"
          @current-change="loadDictTypes"
        />
      </div>
    </section>

    <DictTypeFormDialog v-model="formVisible" :dict-type="editingType" @success="loadDictTypes" />
    <DictItemsDrawer v-model="drawerVisible" :type-id="drawerTypeId" @changed="loadDictTypes" />
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
</style>
