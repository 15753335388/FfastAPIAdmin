<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage, type UploadFile, type UploadInstance, type UploadUserFile } from 'element-plus'
import { Download, UploadFilled } from '@element-plus/icons-vue'

import { ApiError, getErrorMessage } from '@/api/client'
import { downloadUserImportTemplate, importUsers } from '@/api/users'
import type { UserImportError } from '@/types/user'
import { saveBlob } from '@/utils/file'

const MAX_FILE_SIZE = 10 * 1024 * 1024

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const uploadRef = ref<UploadInstance>()
const fileList = ref<UploadUserFile[]>([])
const selectedFile = ref<File | null>(null)
const downloadingTemplate = ref(false)
const importing = ref(false)
const errors = ref<UserImportError[]>([])
const errorMessage = ref('')

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

function resetState(): void {
  selectedFile.value = null
  errors.value = []
  errorMessage.value = ''
  fileList.value = []
  uploadRef.value?.clearFiles()
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    resetState()
    nextTick(() => uploadRef.value?.clearFiles())
  },
)

function extractImportErrors(error: unknown): UserImportError[] {
  if (!(error instanceof ApiError) || !error.data || typeof error.data !== 'object') return []
  const raw = (error.data as { row_errors?: unknown }).row_errors
  if (!Array.isArray(raw)) return []
  return raw.filter(
    (item): item is UserImportError =>
      typeof item === 'object' &&
      item !== null &&
      typeof (item as UserImportError).row === 'number' &&
      typeof (item as UserImportError).message === 'string',
  )
}

async function handleDownloadTemplate(): Promise<void> {
  if (downloadingTemplate.value) return
  downloadingTemplate.value = true
  try {
    const { blob, filename } = await downloadUserImportTemplate()
    saveBlob(blob, filename)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '下载模板失败'))
  } finally {
    downloadingTemplate.value = false
  }
}

function handleFileChange(file: UploadFile): void {
  const raw = file.raw
  if (!raw) return
  if (!raw.name.toLowerCase().endsWith('.xlsx')) {
    ElMessage.warning('仅支持 .xlsx 文件')
    selectedFile.value = null
    uploadRef.value?.clearFiles()
    return
  }
  if (raw.size > MAX_FILE_SIZE) {
    ElMessage.warning('文件大小不能超过 10MB')
    selectedFile.value = null
    uploadRef.value?.clearFiles()
    return
  }
  selectedFile.value = raw
  errors.value = []
  errorMessage.value = ''
}

function handleFileRemove(): void {
  selectedFile.value = null
  errors.value = []
  errorMessage.value = ''
}

function handleExceed(): void {
  ElMessage.warning('一次只能选择一个文件，请先移除已选文件')
}

async function handleSubmit(): Promise<void> {
  if (importing.value) return
  if (!selectedFile.value) {
    ElMessage.warning('请先选择要导入的 .xlsx 文件')
    return
  }

  importing.value = true
  errors.value = []
  errorMessage.value = ''
  try {
    const result = await importUsers(selectedFile.value)
    ElMessage.success(`导入成功，共创建 ${result.created} 个用户`)
    emit('success')
    visible.value = false
  } catch (error) {
    const items = extractImportErrors(error)
    if (items.length > 0) {
      errors.value = items
      errorMessage.value = getErrorMessage(error, '导入数据存在错误')
    } else {
      ElMessage.error(getErrorMessage(error, '导入失败'))
    }
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="导入用户"
    width="640px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-alert
      class="import-tip"
      type="info"
      :closable="false"
      show-icon
      title="请先下载模板并按表头填写"
    >
      <p class="import-tip__desc">
        支持 .xlsx 文件，单次最多 1000 行、10MB。任一数据行校验失败时整个文件都不会导入。
      </p>
      <el-button
        class="template-button"
        link
        type="primary"
        :icon="Download"
        :loading="downloadingTemplate"
        @click="handleDownloadTemplate"
      >
        下载导入模板
      </el-button>
    </el-alert>

    <el-upload
      ref="uploadRef"
      v-model:file-list="fileList"
      class="import-upload"
      drag
      action="#"
      accept=".xlsx"
      :auto-upload="false"
      :limit="1"
      :disabled="importing"
      :on-change="handleFileChange"
      :on-remove="handleFileRemove"
      :on-exceed="handleExceed"
    >
      <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
      <div class="el-upload__text">将 .xlsx 文件拖到此处，或<em>点击选择</em></div>
    </el-upload>

    <div v-if="errors.length > 0" class="import-errors">
      <el-alert
        type="error"
        :closable="false"
        show-icon
        :title="`${errorMessage}（共 ${errors.length} 处错误，未导入任何数据）`"
      />
      <el-table :data="errors" max-height="260" border size="small">
        <el-table-column prop="row" label="行号" width="80" />
        <el-table-column label="字段" width="120">
          <template #default="{ row }">{{ row.field || '-' }}</template>
        </el-table-column>
        <el-table-column prop="message" label="错误信息" min-width="220" />
      </el-table>
    </div>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="importing" @click="handleSubmit">开始导入</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.import-tip {
  margin-bottom: 18px;
}

.import-tip__desc {
  margin: 0;
  line-height: 1.6;
}

.template-button {
  margin-top: 6px;
  padding-left: 0;
}

.import-upload {
  margin-bottom: 16px;
}

.import-errors {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
