<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteFile, downloadFile, getUploadOptions, listFiles } from '@/api/files'
import FileUpload from '@/components/FileUpload.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type { FileItem, FileQuery, UploadOptions } from '@/types/file'
import { formatDateTime } from '@/utils/datetime'
import { formatFileSize, saveBlob } from '@/utils/file'

const auth = useAuthStore()

const files = ref<FileItem[]>([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const typeFilter = ref('all')
const dateRange = ref<[Date, Date] | null>(null)
const pagination = reactive({ page: 1, pageSize: 20 })

const uploadVisible = ref(false)
const uploadBizType = ref('general')
const uploadOptions = ref<UploadOptions | null>(null)

const previewVisible = ref(false)
const previewLoading = ref(false)
const previewUrl = ref('')
const previewRecord = ref<FileItem | null>(null)

const canUpload = computed(() => auth.hasPermission('file:upload'))
const canRead = computed(() => auth.hasPermission('file:read'))
const canDelete = computed(() => auth.hasPermission('file:delete'))

const typeOptions = [
  { label: 'JPEG 图片', value: 'image/jpeg' },
  { label: 'PNG 图片', value: 'image/png' },
  { label: 'GIF 图片', value: 'image/gif' },
  { label: 'WebP 图片', value: 'image/webp' },
  { label: 'PDF 文档', value: 'application/pdf' },
  { label: '纯文本', value: 'text/plain' },
  { label: 'CSV 表格', value: 'text/csv' },
  { label: 'ZIP 压缩包', value: 'application/zip' },
]

const acceptAttr = computed(() =>
  uploadOptions.value
    ? uploadOptions.value.allowed_extensions.map((ext) => `.${ext}`).join(',')
    : undefined,
)

const uploadTip = computed(() =>
  uploadOptions.value
    ? `最大 ${uploadOptions.value.max_size_mb} MB，支持：${uploadOptions.value.allowed_extensions.join('、')}`
    : '',
)

async function loadFiles(): Promise<void> {
  loading.value = true
  try {
    const query: FileQuery = {
      page: pagination.page,
      page_size: pagination.pageSize,
    }
    const kw = keyword.value.trim()
    if (kw) query.keyword = kw
    if (typeFilter.value !== 'all') query.content_type = typeFilter.value
    if (dateRange.value) {
      query.created_from = dateRange.value[0].toISOString()
      query.created_to = dateRange.value[1].toISOString()
    }

    const page = await listFiles(query)
    files.value = page.items
    total.value = page.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载文件列表失败'))
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  pagination.page = 1
  void loadFiles()
}

function handleResetSearch(): void {
  keyword.value = ''
  typeFilter.value = 'all'
  dateRange.value = null
  pagination.page = 1
  void loadFiles()
}

function handleSizeChange(): void {
  pagination.page = 1
  void loadFiles()
}

function handleCurrentChange(): void {
  void loadFiles()
}

async function openUpload(): Promise<void> {
  uploadBizType.value = 'general'
  try {
    uploadOptions.value = await getUploadOptions()
  } catch (error) {
    uploadOptions.value = null
    ElMessage.warning(getErrorMessage(error, '无法获取上传限制，仍可尝试上传'))
  }
  uploadVisible.value = true
}

async function handleUploaded(): Promise<void> {
  uploadVisible.value = false
  pagination.page = 1
  await loadFiles()
}

async function handleDownload(row: FileItem): Promise<void> {
  try {
    const { blob, filename } = await downloadFile(row.id, row.original_name)
    saveBlob(blob, filename)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '下载失败'))
  }
}

function revokePreview(): void {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = ''
  }
}

async function handlePreview(row: FileItem): Promise<void> {
  previewLoading.value = true
  try {
    const { blob } = await downloadFile(row.id, row.original_name, true)
    revokePreview()
    previewUrl.value = URL.createObjectURL(blob)
    previewRecord.value = row
    previewVisible.value = true
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '预览失败'))
  } finally {
    previewLoading.value = false
  }
}

function handlePreviewClosed(): void {
  revokePreview()
  previewRecord.value = null
}

async function handleDelete(row: FileItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除文件「${row.original_name}」吗？删除后无法恢复，物理文件也会被清理。`,
      '删除文件',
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
    await deleteFile(row.id)
    ElMessage.success('文件已删除')
    if (files.value.length === 1 && pagination.page > 1) {
      pagination.page -= 1
    }
    await loadFiles()
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

onMounted(() => {
  void loadFiles()
})

onBeforeUnmount(revokePreview)
</script>

<template>
  <div>
    <PageHeader title="文件管理" description="上传、检索、预览与下载文件，所有访问均经过权限校验。">
      <el-button :icon="Refresh" :loading="loading" @click="loadFiles">刷新</el-button>
      <el-button v-if="canUpload" type="primary" :icon="Plus" @click="openUpload">
        上传文件
      </el-button>
    </PageHeader>

    <section class="page-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索文件名"
          clearable
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
        />
        <el-select v-model="typeFilter">
          <el-option label="全部类型" value="all" />
          <el-option
            v-for="item in typeOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-date-picker
          v-model="dateRange"
          type="datetimerange"
          start-placeholder="上传开始时间"
          end-placeholder="上传结束时间"
          range-separator="至"
        />
        <el-button type="primary" :icon="Search" @click="handleSearch">查询</el-button>
        <el-button @click="handleResetSearch">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="files" row-key="id" stripe>
        <el-table-column
          prop="original_name"
          label="文件名"
          min-width="220"
          show-overflow-tooltip
        />
        <el-table-column prop="content_type" label="类型" min-width="150" show-overflow-tooltip />
        <el-table-column label="大小" width="110">
          <template #default="{ row }">{{ formatFileSize(row.size) }}</template>
        </el-table-column>
        <el-table-column label="业务类型" width="120">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.biz_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上传人" width="100">
          <template #default="{ row }">
            {{ row.uploader_id ?? '-' }}
          </template>
        </el-table-column>
        <el-table-column label="上传时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canRead || canDelete" label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button
                v-if="canRead && row.previewable"
                link
                type="primary"
                size="small"
                :loading="previewLoading && previewRecord?.id === row.id"
                @click="handlePreview(row)"
              >
                预览
              </el-button>
              <el-button
                v-if="canRead"
                link
                type="primary"
                size="small"
                @click="handleDownload(row)"
              >
                下载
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
          @current-change="handleCurrentChange"
        />
      </div>
    </section>

    <el-dialog
      v-model="uploadVisible"
      title="上传文件"
      width="520px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form label-width="80px">
        <el-form-item label="业务类型">
          <el-input
            v-model="uploadBizType"
            maxlength="50"
            placeholder="如 avatar、contract，默认 general"
            clearable
          />
        </el-form-item>
      </el-form>
      <FileUpload
        :biz-type="uploadBizType.trim() || 'general'"
        :accept="acceptAttr"
        :max-size-mb="uploadOptions?.max_size_mb"
        :tip="uploadTip"
        @uploaded="handleUploaded"
      />
    </el-dialog>

    <el-dialog
      v-model="previewVisible"
      :title="previewRecord?.original_name || '文件预览'"
      width="820px"
      @closed="handlePreviewClosed"
    >
      <div v-if="previewUrl" class="preview-box">
        <iframe
          v-if="previewRecord?.content_type === 'application/pdf'"
          :src="previewUrl"
          class="preview-frame"
          title="PDF 预览"
        />
        <img v-else :src="previewUrl" :alt="previewRecord?.original_name" class="preview-image" />
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}

.preview-box {
  display: flex;
  justify-content: center;
  max-height: 70vh;
  overflow: auto;
}

.preview-image {
  max-width: 100%;
  max-height: 70vh;
  object-fit: contain;
}

.preview-frame {
  width: 100%;
  height: 70vh;
  border: none;
}

.filter-bar :deep(.el-date-editor) {
  width: 360px;
}
</style>
