<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import {
  deleteNotification,
  listMyNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '@/api/notifications'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notification'
import type { NotificationItem, NotificationQuery } from '@/types/notification'
import { formatDateTime } from '@/utils/datetime'
import EmailSendDialog from '@/views/notifications/EmailSendDialog.vue'
import NotificationSendDialog from '@/views/notifications/NotificationSendDialog.vue'

const auth = useAuthStore()
const notificationStore = useNotificationStore()

const notifications = ref<NotificationItem[]>([])
const total = ref(0)
const loading = ref(false)
const readFilter = ref<'all' | 'unread' | 'read'>('all')
const pagination = reactive({ page: 1, pageSize: 20 })
const markingAll = ref(false)
const sendVisible = ref(false)
const emailVisible = ref(false)

const canSend = computed(() => auth.hasPermission('notification:send'))
const canSendEmail = computed(() => auth.hasPermission('email:send'))

const LEVEL_LABELS: Record<string, string> = {
  info: '信息',
  success: '成功',
  warning: '提醒',
  error: '错误',
}
const LEVEL_TAGS: Record<string, 'primary' | 'success' | 'warning' | 'danger'> = {
  info: 'primary',
  success: 'success',
  warning: 'warning',
  error: 'danger',
}

function levelLabel(level: string): string {
  return LEVEL_LABELS[level] ?? level
}

function levelTag(level: string): 'primary' | 'success' | 'warning' | 'danger' {
  return LEVEL_TAGS[level] ?? 'primary'
}

async function loadNotifications(): Promise<void> {
  loading.value = true
  try {
    const query: NotificationQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    if (readFilter.value !== 'all') {
      query.is_read = readFilter.value === 'read'
    }
    const page = await listMyNotifications(query)
    notifications.value = page.items
    total.value = page.total
    void notificationStore.fetchUnreadCount()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载消息通知失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadNotifications()
}

function handleResetSearch(): void {
  readFilter.value = 'all'
  pagination.page = 1
  void loadNotifications()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadNotifications()
}

function handleCurrentChange(): void {
  void loadNotifications()
}

async function handleMarkRead(item: NotificationItem): Promise<void> {
  if (item.is_read) return
  try {
    await markNotificationRead(item.id)
    await loadNotifications()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '操作失败'))
  }
}

async function handleMarkAllRead(): Promise<void> {
  if (markingAll.value) return
  markingAll.value = true
  try {
    const result = await markAllNotificationsRead()
    ElMessage.success(`已将 ${result.updated} 条通知标为已读`)
    await loadNotifications()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '操作失败'))
  } finally {
    markingAll.value = false
  }
}

async function handleDelete(item: NotificationItem): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定删除通知「${item.title}」吗？`, '删除通知', {
      type: 'warning',
      confirmButtonText: '确认删除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return
  }

  try {
    await deleteNotification(item.id)
    ElMessage.success('通知已删除')
    if (notifications.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadNotifications()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

async function handleSent(): Promise<void> {
  pagination.page = 1
  await loadNotifications()
}

onMounted(() => {
  void loadNotifications()
})
</script>

<template>
  <div>
    <PageHeader title="消息通知" description="查看发给当前账号的站内通知，并管理已读状态。">
      <el-button :icon="Refresh" :loading="loading" @click="loadNotifications">刷新</el-button>
      <el-button
        :loading="markingAll"
        :disabled="notificationStore.unreadCount === 0"
        @click="handleMarkAllRead"
      >
        全部已读
      </el-button>
      <el-button v-if="canSend" type="primary" :icon="Plus" @click="sendVisible = true">
        发送通知
      </el-button>
      <el-button v-if="canSendEmail" @click="emailVisible = true">发送邮件</el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-select v-model="readFilter">
          <el-option label="全部通知" value="all" />
          <el-option label="未读" value="unread" />
          <el-option label="已读" value="read" />
        </el-select>
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleResetSearch">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="notifications" row-key="id" stripe>
        <el-table-column label="级别" width="90">
          <template #default="{ row }">
            <el-tag :type="levelTag(row.level)" size="small" effect="plain">
              {{ levelLabel(row.level) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column prop="title" label="标题" min-width="180">
          <template #default="{ row }">
            <span :class="{ 'unread-title': !row.is_read }">{{ row.title }}</span>
          </template>
        </el-table-column>

        <el-table-column prop="content" label="内容" min-width="240" show-overflow-tooltip />

        <el-table-column label="发送人" width="110">
          <template #default="{ row }">{{ row.sender_name || '系统' }}</template>
        </el-table-column>

        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>

        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_read ? 'info' : 'danger'" size="small" effect="plain">
              {{ row.is_read ? '已读' : '未读' }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="!row.is_read"
                link
                type="primary"
                size="small"
                @click="handleMarkRead(row)"
              >
                标为已读
              </el-button>
              <el-button link type="danger" size="small" @click="handleDelete(row)">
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

    <NotificationSendDialog v-model="sendVisible" @success="handleSent" />

    <EmailSendDialog v-model="emailVisible" />
  </div>
</template>

<style scoped>
.unread-title {
  font-weight: 600;
}

.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
</style>
