<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { getTask, listTasks, retryTask } from '@/api/tasks'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { TaskItem, TaskQuery, TaskStatus } from '@/types/task'
import { formatDateTime } from '@/utils/datetime'

const auth = useAuthStore()

const tasks = ref<TaskItem[]>([])
const total = ref(0)
const loading = ref(false)
const statusFilter = ref<'all' | TaskStatus>('all')
const typeFilter = ref('')
const keyword = ref('')
const dateRange = ref<[Date, Date] | null>(null)
const pagination = reactive({ page: 1, pageSize: 20 })

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailTask = ref<TaskItem | null>(null)
const retryingId = ref<number | null>(null)

const canRetry = computed(() => auth.hasPermission('task:retry'))

const STATUS_LABELS: Record<string, string> = {
  pending: '待执行',
  running: '执行中',
  success: '成功',
  failed: '失败',
}
const STATUS_TAGS: Record<string, 'info' | 'warning' | 'success' | 'danger'> = {
  pending: 'info',
  running: 'warning',
  success: 'success',
  failed: 'danger',
}

function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status
}

function statusTag(status: string): 'info' | 'warning' | 'success' | 'danger' {
  return STATUS_TAGS[status] ?? 'info'
}

const payloadText = computed(() =>
  detailTask.value ? JSON.stringify(detailTask.value.payload, null, 2) : '',
)

async function loadTasks(): Promise<void> {
  loading.value = true
  try {
    const query: TaskQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    if (statusFilter.value !== 'all') query.status = statusFilter.value
    const taskType = typeFilter.value.trim()
    if (taskType) query.task_type = taskType
    const kw = keyword.value.trim()
    if (kw) query.keyword = kw
    if (dateRange.value) {
      query.created_from = dateRange.value[0].toISOString()
      query.created_to = dateRange.value[1].toISOString()
    }
    const page = await listTasks(query)
    tasks.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载任务列表失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadTasks()
}

function handleResetSearch(): void {
  statusFilter.value = 'all'
  typeFilter.value = ''
  keyword.value = ''
  dateRange.value = null
  pagination.page = 1
  void loadTasks()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadTasks()
}

function handleCurrentChange(): void {
  void loadTasks()
}

async function openDetail(task: TaskItem): Promise<void> {
  detailTask.value = task
  detailVisible.value = true
  detailLoading.value = true
  try {
    detailTask.value = await getTask(task.id)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载任务详情失败'))
  } finally {
    detailLoading.value = false
  }
}

async function handleRetry(task: TaskItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定重新执行任务 #${task.id}（${task.task_type}）吗？`,
      '重试任务',
      {
        type: 'warning',
        confirmButtonText: '确认重试',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  retryingId.value = task.id
  try {
    const updated = await retryTask(task.id)
    if (updated.status === 'success') {
      ElMessage.success('任务已重试并执行成功')
    } else if (updated.status === 'failed') {
      ElMessage.warning('任务已重新执行，但仍然失败')
    } else {
      ElMessage.success('任务已重新提交')
    }
    if (detailVisible.value && detailTask.value?.id === updated.id) {
      detailTask.value = updated
    }
    await loadTasks()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重试任务失败'))
  } finally {
    retryingId.value = null
  }
}

onMounted(() => {
  void loadTasks()
})
</script>

<template>
  <div>
    <PageHeader
      title="任务管理"
      description="查看异步任务的执行状态、结果与失败原因，并可重试失败任务。"
    >
      <el-button :icon="Refresh" :loading="loading" @click="loadTasks">刷新</el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-select v-model="statusFilter" placeholder="全部状态">
          <el-option label="全部状态" value="all" />
          <el-option label="待执行" value="pending" />
          <el-option label="执行中" value="running" />
          <el-option label="成功" value="success" />
          <el-option label="失败" value="failed" />
        </el-select>
        <el-input v-model="typeFilter" placeholder="任务类型，如 email.send" clearable />
        <el-input
          v-model="keyword"
          placeholder="搜索任务类型或创建人"
          :prefix-icon="Search"
          clearable
          @keyup.enter="handleSearch"
        />
        <el-date-picker
          v-model="dateRange"
          type="datetimerange"
          start-placeholder="开始时间"
          end-placeholder="结束时间"
          range-separator="至"
        />
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleResetSearch">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="tasks" row-key="id" stripe>
        <el-table-column prop="id" label="ID" width="80" />

        <el-table-column prop="task_type" label="任务类型" min-width="140" />

        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small" effect="plain">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="尝试次数" width="100">
          <template #default="{ row }">{{ row.attempts }} / {{ row.max_attempts }}</template>
        </el-table-column>

        <el-table-column label="创建人" min-width="110">
          <template #default="{ row }">{{ row.created_by_username || '系统' }}</template>
        </el-table-column>

        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>

        <el-table-column label="完成时间" width="170">
          <template #default="{ row }">
            {{ row.finished_at ? formatDateTime(row.finished_at) : '-' }}
          </template>
        </el-table-column>

        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
              <el-button
                v-if="canRetry && row.status === 'failed'"
                link
                type="warning"
                size="small"
                :loading="retryingId === row.id"
                @click="handleRetry(row)"
              >
                重试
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

    <el-drawer v-model="detailVisible" title="任务详情" size="480px" destroy-on-close>
      <div v-loading="detailLoading">
        <template v-if="detailTask">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="任务 ID">{{ detailTask.id }}</el-descriptions-item>
            <el-descriptions-item label="任务类型">{{ detailTask.task_type }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="statusTag(detailTask.status)" size="small" effect="plain">
                {{ statusLabel(detailTask.status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="尝试次数">
              {{ detailTask.attempts }} / {{ detailTask.max_attempts }}
            </el-descriptions-item>
            <el-descriptions-item label="创建人">
              {{ detailTask.created_by_username || '系统' }}
            </el-descriptions-item>
            <el-descriptions-item label="创建时间">
              {{ formatDateTime(detailTask.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="开始时间">
              {{ detailTask.started_at ? formatDateTime(detailTask.started_at) : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="完成时间">
              {{ detailTask.finished_at ? formatDateTime(detailTask.finished_at) : '-' }}
            </el-descriptions-item>
          </el-descriptions>

          <div class="detail-block">
            <h4>任务参数</h4>
            <pre class="detail-pre">{{ payloadText }}</pre>
          </div>

          <div v-if="detailTask.result" class="detail-block">
            <h4>执行结果</h4>
            <pre class="detail-pre">{{ detailTask.result }}</pre>
          </div>

          <div v-if="detailTask.last_error" class="detail-block">
            <h4>错误信息</h4>
            <pre class="detail-pre detail-pre--error">{{ detailTask.last_error }}</pre>
          </div>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}

.detail-block {
  margin-top: 18px;
}

.detail-block h4 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
}

.detail-pre {
  padding: 10px 12px;
  margin: 0;
  overflow-x: auto;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 6px;
}

.detail-pre--error {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}
</style>
