<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { UploadRawFile, UploadRequestOptions } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { uploadFile } from '@/api/files'
import type { FileItem } from '@/types/file'

const props = withDefaults(
  defineProps<{
    bizType?: string
    disabled?: boolean
    accept?: string
    maxSizeMb?: number
    tip?: string
  }>(),
  {
    bizType: undefined,
    disabled: false,
    accept: undefined,
    maxSizeMb: undefined,
    tip: '',
  },
)

const emit = defineEmits<{
  uploaded: [file: FileItem]
  error: [message: string]
}>()

const uploading = ref(false)
const progress = ref(0)

function fail(message: string): false {
  ElMessage.error(message)
  emit('error', message)
  return false
}

/** 客户端预检只改善体验，服务端仍会做最终的类型与大小校验。 */
function beforeUpload(rawFile: UploadRawFile): boolean {
  if (rawFile.size === 0) return fail('不能上传空文件')

  if (props.maxSizeMb && rawFile.size > props.maxSizeMb * 1024 * 1024) {
    return fail(`文件大小不能超过 ${props.maxSizeMb} MB`)
  }

  if (props.accept) {
    const allowed = props.accept
      .split(',')
      .map((item) => item.trim().toLowerCase())
      .filter(Boolean)
    const lowerName = rawFile.name.toLowerCase()
    if (allowed.length > 0 && !allowed.some((ext) => lowerName.endsWith(ext))) {
      return fail(`不支持的文件类型，仅允许：${allowed.join('、')}`)
    }
  }
  return true
}

async function handleRequest(options: UploadRequestOptions): Promise<void> {
  uploading.value = true
  progress.value = 0
  try {
    const file = await uploadFile(options.file as File, {
      bizType: props.bizType,
      onProgress: (percent) => {
        progress.value = percent
      },
    })
    ElMessage.success(`上传成功：${file.original_name}`)
    emit('uploaded', file)
    options.onSuccess(file)
  } catch (error) {
    const message = getErrorMessage(error, '上传失败')
    ElMessage.error(message)
    emit('error', message)
    options.onError(error as never)
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="file-upload">
    <el-upload
      drag
      action="#"
      :show-file-list="false"
      :disabled="disabled || uploading"
      :accept="accept"
      :before-upload="beforeUpload"
      :http-request="handleRequest"
    >
      <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
      <div class="el-upload__text">将文件拖到此处，或<em>点击上传</em></div>
    </el-upload>
    <p v-if="tip" class="file-upload__tip">{{ tip }}</p>
    <el-progress
      v-if="uploading"
      class="file-upload__progress"
      :percentage="progress"
      :stroke-width="8"
    />
  </div>
</template>

<style scoped>
.file-upload__tip {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--app-text-secondary);
}

.file-upload__progress {
  margin-top: 12px;
}
</style>
