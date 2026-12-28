<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CopyDocument, Refresh, Search, VideoPlay } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import {
  getOpsConfig,
  getPipelineRunDetail,
  listDeployments,
  listPipelineRuns,
  rerunPipeline,
  rollbackDeployment,
  syncOpsSecrets,
  triggerPipeline,
  updateOpsConfig,
} from '@/api/ops'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  DeployRecord,
  OpsConfig,
  OpsConfigUpdate,
  PipelineJob,
  PipelineRun,
} from '@/types/ops'
import { formatDateTime } from '@/utils/datetime'

const auth = useAuthStore()
const canConfig = computed(() => auth.hasPermission('ops:config'))
const canRun = computed(() => auth.hasPermission('ops:run'))
const githubConfigured = computed(() =>
  Boolean(
    config.value?.github_owner && config.value?.github_repo && config.value?.has_github_token,
  ),
)

const activeTab = ref<'pipeline' | 'config' | 'history'>('pipeline')

// ---------- 配置 ----------
const config = ref<OpsConfig | null>(null)
const configLoading = ref(false)
const saving = ref(false)
const syncing = ref(false)
const corsText = ref('')

interface OpsForm {
  github_owner: string
  github_repo: string
  github_workflow: string
  github_branch: string
  deploy_host: string
  deploy_port: number
  deploy_user: string
  deploy_auth_type: 'key' | 'password'
  deploy_dir: string
  web_root: string
  public_url: string
  email_backend: 'console' | 'smtp'
  smtp_host: string
  smtp_port: number
  smtp_username: string
  smtp_from: string
  smtp_from_name: string
  smtp_use_tls: boolean
  smtp_start_tls: boolean
  smtp_timeout: number
}

const form = reactive<OpsForm>({
  github_owner: '',
  github_repo: '',
  github_workflow: 'ci-cd.yml',
  github_branch: 'main',
  deploy_host: '',
  deploy_port: 22,
  deploy_user: '',
  deploy_auth_type: 'key',
  deploy_dir: '/opt/fastapi-admin/deploy',
  web_root: '/var/www/fastapi-admin',
  public_url: '',
  email_backend: 'console',
  smtp_host: '',
  smtp_port: 587,
  smtp_username: '',
  smtp_from: '',
  smtp_from_name: 'FastAPI Admin',
  smtp_use_tls: false,
  smtp_start_tls: true,
  smtp_timeout: 15,
})

const secrets = reactive({
  github_token: '',
  deploy_ssh_key: '',
  deploy_ssh_password: '',
  smtp_password: '',
  clearGithubToken: false,
  clearSshKey: false,
  clearSshPassword: false,
  clearSmtpPassword: false,
})

watch(
  () => form.smtp_use_tls,
  (value) => {
    if (value) form.smtp_start_tls = false
  },
)
watch(
  () => form.smtp_start_tls,
  (value) => {
    if (value) form.smtp_use_tls = false
  },
)

function applyConfigToForm(cfg: OpsConfig): void {
  form.github_owner = cfg.github_owner ?? ''
  form.github_repo = cfg.github_repo ?? ''
  form.github_workflow = cfg.github_workflow || 'ci-cd.yml'
  form.github_branch = cfg.github_branch || 'main'
  form.deploy_host = cfg.deploy_host ?? ''
  form.deploy_port = cfg.deploy_port
  form.deploy_user = cfg.deploy_user ?? ''
  form.deploy_auth_type = cfg.deploy_auth_type
  form.deploy_dir = cfg.deploy_dir
  form.web_root = cfg.web_root
  form.public_url = cfg.public_url ?? ''
  form.email_backend = cfg.email_backend
  form.smtp_host = cfg.smtp_host ?? ''
  form.smtp_port = cfg.smtp_port
  form.smtp_username = cfg.smtp_username ?? ''
  form.smtp_from = cfg.smtp_from ?? ''
  form.smtp_from_name = cfg.smtp_from_name
  form.smtp_use_tls = cfg.smtp_use_tls
  form.smtp_start_tls = cfg.smtp_start_tls
  form.smtp_timeout = cfg.smtp_timeout
  corsText.value = cfg.cors_origins.join('\n')
  secrets.github_token = ''
  secrets.deploy_ssh_key = ''
  secrets.deploy_ssh_password = ''
  secrets.smtp_password = ''
  secrets.clearGithubToken = false
  secrets.clearSshKey = false
  secrets.clearSshPassword = false
  secrets.clearSmtpPassword = false
}

async function loadConfig(): Promise<void> {
  configLoading.value = true
  try {
    const cfg = await getOpsConfig()
    config.value = cfg
    applyConfigToForm(cfg)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载运维配置失败'))
  } finally {
    configLoading.value = false
  }
}

function blankToNull(value: string): string | null {
  const text = value.trim()
  return text || null
}

function buildPayload(): OpsConfigUpdate {
  const origins = corsText.value
    .split(/[\n,]+/)
    .map((item) => item.trim().replace(/\/$/, ''))
    .filter(Boolean)
  const payload: OpsConfigUpdate = {
    github_owner: blankToNull(form.github_owner),
    github_repo: blankToNull(form.github_repo),
    github_workflow: form.github_workflow.trim() || 'ci-cd.yml',
    github_branch: form.github_branch.trim() || 'main',
    deploy_host: blankToNull(form.deploy_host),
    deploy_port: Number(form.deploy_port) || 22,
    deploy_user: blankToNull(form.deploy_user),
    deploy_auth_type: form.deploy_auth_type,
    deploy_dir: form.deploy_dir.trim() || '/opt/fastapi-admin/deploy',
    web_root: form.web_root.trim() || '/var/www/fastapi-admin',
    public_url: blankToNull(form.public_url),
    email_backend: form.email_backend,
    smtp_host: blankToNull(form.smtp_host),
    smtp_port: Number(form.smtp_port) || 587,
    smtp_username: blankToNull(form.smtp_username),
    smtp_from: blankToNull(form.smtp_from),
    smtp_from_name: form.smtp_from_name.trim() || 'FastAPI Admin',
    smtp_use_tls: form.smtp_use_tls,
    smtp_start_tls: form.smtp_start_tls,
    smtp_timeout: Number(form.smtp_timeout) || 15,
    cors_origins: origins,
  }
  if (secrets.github_token.trim()) payload.github_token = secrets.github_token.trim()
  if (secrets.clearGithubToken) payload.clear_github_token = true
  if (secrets.deploy_ssh_key.trim()) payload.deploy_ssh_key = secrets.deploy_ssh_key
  if (secrets.clearSshKey) payload.clear_deploy_ssh_key = true
  if (secrets.deploy_ssh_password.trim())
    payload.deploy_ssh_password = secrets.deploy_ssh_password.trim()
  if (secrets.clearSshPassword) payload.clear_deploy_ssh_password = true
  if (secrets.smtp_password.trim()) payload.smtp_password = secrets.smtp_password.trim()
  if (secrets.clearSmtpPassword) payload.clear_smtp_password = true
  return payload
}

async function saveConfig(silent = false): Promise<boolean> {
  if (!canConfig.value || saving.value) return false
  saving.value = true
  try {
    const updated = await updateOpsConfig(buildPayload())
    config.value = updated
    applyConfigToForm(updated)
    if (!silent) ElMessage.success('运维配置已保存')
    return true
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存运维配置失败'))
    return false
  } finally {
    saving.value = false
  }
}

async function handleSyncSecrets(): Promise<void> {
  if (!canConfig.value || syncing.value) return
  try {
    await ElMessageBox.confirm(
      '将把当前配置同步写入 GitHub 仓库 Actions Secrets（部署目标、凭据、SMTP 白名单配置）。',
      '同步到 GitHub Secrets',
      { type: 'warning', confirmButtonText: '保存并同步', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  if (!(await saveConfig(true))) return
  syncing.value = true
  try {
    const result = await syncOpsSecrets()
    ElMessage.success(`${result.message}（${result.synced.length} 项）`)
    await loadConfig()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '同步 GitHub Secrets 失败'))
    await loadConfig()
  } finally {
    syncing.value = false
  }
}

function githubRunUrl(runId: number | null): string | null {
  if (!runId || !config.value?.github_owner || !config.value?.github_repo) return null
  return `https://github.com/${config.value.github_owner}/${config.value.github_repo}/actions/runs/${runId}`
}

async function copyPublicKey(): Promise<void> {
  const key = config.value?.ssh_public_key
  if (!key) return
  try {
    await navigator.clipboard.writeText(key)
    ElMessage.success('公钥已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择文本复制')
  }
}

// ---------- 流水线 ----------
const runs = ref<PipelineRun[]>([])
const runTotal = ref(0)
const runsLoading = ref(false)
const runsError = ref('')
const runPage = reactive({ page: 1, perPage: 20 })
const workflowFilter = ref<'all' | 'ci-cd' | 'ops'>('all')
const statusFilter = ref('all')
const branchFilter = ref('')

const triggerVisible = ref(false)
const triggerSaving = ref(false)
const triggerForm = reactive({ branch: 'main', deploy: false, note: '' })
const opsActionLoading = ref(false)

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailRun = ref<PipelineRun | null>(null)
const detailJobs = ref<PipelineJob[]>([])

const STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  in_progress: '运行中',
  waiting: '等待中',
  pending: '等待中',
  requested: '排队中',
  completed: '已完成',
}
const CONCLUSION_LABELS: Record<string, string> = {
  success: '成功',
  failure: '失败',
  cancelled: '已取消',
  skipped: '已跳过',
  neutral: '中性',
  timed_out: '超时',
  action_required: '需处理',
  startup_failure: '启动失败',
}

function statusLabel(run: PipelineRun): string {
  if (run.status === 'completed') {
    return CONCLUSION_LABELS[run.conclusion ?? ''] ?? run.conclusion ?? '已完成'
  }
  return STATUS_LABELS[run.status ?? ''] ?? run.status ?? '-'
}

function statusTag(run: PipelineRun): 'success' | 'danger' | 'warning' | 'info' | 'primary' {
  if (run.status !== 'completed') return 'primary'
  switch (run.conclusion) {
    case 'success':
      return 'success'
    case 'failure':
    case 'timed_out':
    case 'startup_failure':
      return 'danger'
    case 'cancelled':
      return 'info'
    default:
      return 'warning'
  }
}

function conclusionTag(
  conclusion: string | null | undefined,
): 'success' | 'danger' | 'warning' | 'info' | 'primary' {
  if (conclusion === 'success') return 'success'
  if (conclusion === 'failure' || conclusion === 'timed_out' || conclusion === 'startup_failure') {
    return 'danger'
  }
  if (conclusion === 'cancelled' || conclusion === 'skipped') return 'info'
  if (!conclusion) return 'primary'
  return 'warning'
}

function shortSha(sha: string): string {
  return sha ? sha.slice(0, 7) : '-'
}

async function loadRuns(silent = false): Promise<void> {
  if (!githubConfigured.value) {
    runs.value = []
    runTotal.value = 0
    runsError.value = ''
    return
  }
  if (!silent) runsLoading.value = true
  try {
    const result = await listPipelineRuns({
      workflow: workflowFilter.value === 'all' ? undefined : workflowFilter.value,
      status: statusFilter.value === 'all' ? undefined : statusFilter.value,
      branch: branchFilter.value.trim() || undefined,
      page: runPage.page,
      per_page: runPage.perPage,
    })
    runs.value = result.items
    runTotal.value = result.total
    runsError.value = ''
  } catch (error) {
    if (!silent) {
      runs.value = []
      runTotal.value = 0
      runsError.value = getErrorMessage(error, '加载流水线运行失败')
    }
  } finally {
    runsLoading.value = false
  }
}

watch(githubConfigured, (configured) => {
  if (configured && activeTab.value === 'pipeline') void loadRuns()
})

function handleRunSearch(): void {
  runPage.page = 1
  void loadRuns()
}

function handleRunReset(): void {
  workflowFilter.value = 'all'
  statusFilter.value = 'all'
  branchFilter.value = ''
  runPage.page = 1
  void loadRuns()
}

async function openDetail(run: PipelineRun): Promise<void> {
  detailRun.value = run
  detailJobs.value = []
  detailVisible.value = true
  detailLoading.value = true
  try {
    const detail = await getPipelineRunDetail(run.id)
    detailJobs.value = detail.jobs
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载流水线详情失败'))
  } finally {
    detailLoading.value = false
  }
}

function openTrigger(): void {
  if (!githubConfigured.value) {
    ElMessage.warning('请先配置 GitHub 集成并同步 Secrets')
    return
  }
  triggerForm.branch = form.github_branch || 'main'
  triggerForm.deploy = false
  triggerForm.note = ''
  triggerVisible.value = true
}

async function handleTriggerSubmit(): Promise<void> {
  if (triggerSaving.value) return
  triggerSaving.value = true
  try {
    const result = await triggerPipeline({
      workflow: 'ci-cd',
      ref: triggerForm.branch.trim() || 'main',
      deploy: triggerForm.deploy,
      note: triggerForm.note.trim() || undefined,
    })
    ElMessage.success(result.message)
    triggerVisible.value = false
    await loadRuns()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '触发流水线失败'))
  } finally {
    triggerSaving.value = false
  }
}

async function handleRerun(run: PipelineRun, failedOnly: boolean): Promise<void> {
  if (!canRun.value) return
  try {
    await ElMessageBox.confirm(
      `确定${failedOnly ? '重跑失败的作业' : '重跑整个运行'} #${run.run_number ?? run.id} 吗？`,
      '重跑流水线',
      { type: 'warning', confirmButtonText: '确认重跑', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await rerunPipeline(run.id, failedOnly)
    ElMessage.success('已提交重跑请求')
    await loadRuns()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重跑失败'))
  }
}

async function handleOpsAction(operation: 'test-connection' | 'apply-env'): Promise<void> {
  if (!canRun.value || opsActionLoading.value) return
  const title = operation === 'test-connection' ? '测试服务器连接' : '应用服务器配置'
  const desc =
    operation === 'test-connection'
      ? '将触发 ops 工作流只读检查 SSH、Docker、Nginx、部署目录与网络。'
      : '将把已同步的 SMTP / CORS 白名单配置写入服务器 .env.production 并重启 api/worker。'
  try {
    await ElMessageBox.confirm(desc, title, {
      type: 'warning',
      confirmButtonText: '确认执行',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  if (!(await saveConfig(true))) return
  opsActionLoading.value = true
  try {
    const result = await triggerPipeline({ workflow: 'ops', operation })
    ElMessage.success(result.message)
    await loadConfig()
    activeTab.value = 'pipeline'
    await loadRuns()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, `${title}失败`))
  } finally {
    opsActionLoading.value = false
  }
}

async function handleDeployNow(): Promise<void> {
  if (!canRun.value) return
  try {
    await ElMessageBox.confirm(
      '将触发 CI/CD 流水线（deploy=true）：构建并推送镜像后通过 SSH 部署到当前配置的服务器。',
      '立即部署',
      { type: 'warning', confirmButtonText: '确认部署', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  if (!(await saveConfig(true))) return
  try {
    const result = await triggerPipeline({
      workflow: 'ci-cd',
      ref: form.github_branch.trim() || 'main',
      deploy: true,
    })
    ElMessage.success(result.message)
    activeTab.value = 'pipeline'
    await loadRuns()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '触发部署失败'))
  }
}

let pollTimer: number | undefined

function startPolling(): void {
  pollTimer = window.setInterval(() => {
    if (activeTab.value !== 'pipeline' || runsLoading.value || !githubConfigured.value) return
    const active = runs.value.some(
      (run) => run.status === 'queued' || run.status === 'in_progress' || run.status === 'waiting',
    )
    if (active) void loadRuns(true)
  }, 15000)
}

// ---------- 部署历史 ----------
const deployments = ref<DeployRecord[]>([])
const deployTotal = ref(0)
const deployLoading = ref(false)
const deployError = ref('')
const deployPage = reactive({ page: 1, pageSize: 20 })
const rollingBackId = ref<number | null>(null)

const DEPLOY_STATUS_LABELS: Record<string, string> = {
  pending: '等待中',
  running: '执行中',
  success: '成功',
  failed: '失败',
  cancelled: '已取消',
}
const TRIGGER_LABELS: Record<string, string> = {
  manual: '手动',
  push: '自动推送',
  rollback: '回滚',
}

function deployStatusTag(status: string): 'success' | 'danger' | 'warning' | 'info' | 'primary' {
  if (status === 'success') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'running') return 'warning'
  if (status === 'cancelled') return 'info'
  return 'primary'
}

function deployStatusLabel(status: string): string {
  return DEPLOY_STATUS_LABELS[status] ?? status
}

function deployGithubUrl(record: DeployRecord): string | null {
  if (!record.workflow_run_id || !config.value?.github_owner || !config.value?.github_repo) {
    return null
  }
  return `https://github.com/${config.value.github_owner}/${config.value.github_repo}/actions/runs/${record.workflow_run_id}`
}

async function loadDeployments(): Promise<void> {
  deployLoading.value = true
  try {
    const page = await listDeployments({
      page: deployPage.page,
      page_size: deployPage.pageSize,
    })
    deployments.value = page.items
    deployTotal.value = page.total
    deployError.value = ''
  } catch (error) {
    deployments.value = []
    deployTotal.value = 0
    deployError.value = getErrorMessage(error, '加载部署历史失败')
  } finally {
    deployLoading.value = false
  }
}

function handleDeploySearch(): void {
  deployPage.page = 1
  void loadDeployments()
}

async function handleRollback(record: DeployRecord): Promise<void> {
  if (!canRun.value || rollingBackId.value !== null) return
  let reason = ''
  try {
    const result = await ElMessageBox.prompt(
      `将回滚后端镜像到 ${record.image_tag}，并在存在快照时恢复对应前端静态文件。\n` +
        '不会降级或恢复数据库结构，请确认旧版本兼容当前数据库。',
      '回滚部署',
      {
        type: 'warning',
        confirmButtonText: '确认回滚',
        cancelButtonText: '取消',
        inputPlaceholder: '回滚原因（可选）',
        inputValue: '',
        inputValidator: (value: string) => (value ?? '').length <= 255 || '最多 255 个字符',
      },
    )
    reason = result.value?.trim() ?? ''
  } catch {
    return
  }
  rollingBackId.value = record.id
  try {
    await rollbackDeployment(record.id, { note: reason || undefined })
    ElMessage.success(`已触发回滚至 ${record.image_tag}`)
    await Promise.all([loadDeployments(), loadRuns(true), loadConfig()])
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '触发回滚失败'))
  } finally {
    rollingBackId.value = null
  }
}

async function handleTabChange(): Promise<void> {
  if (activeTab.value === 'pipeline') {
    await loadRuns()
  } else if (activeTab.value === 'history') {
    await loadDeployments()
  } else {
    await loadConfig()
  }
}

onMounted(async () => {
  await loadConfig()
  await loadRuns()
  startPolling()
})

onBeforeUnmount(() => {
  if (pollTimer !== undefined) window.clearInterval(pollTimer)
})
</script>

<template>
  <div>
    <PageHeader
      title="运维发布"
      description="查看并触发 GitHub Actions 流水线，管理部署目标、凭据与服务器白名单配置（敏感值仅加密保存不回显）。"
    >
      <el-button
        :icon="Refresh"
        :loading="runsLoading || configLoading || deployLoading"
        @click="handleTabChange"
      >
        刷新
      </el-button>
    </PageHeader>

    <section class="page-card">
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="流水线" name="pipeline">
          <el-alert
            v-if="runsError"
            class="ops-alert"
            type="warning"
            :closable="false"
            show-icon
            :title="runsError"
          >
            <el-button v-if="canConfig" link type="primary" @click="activeTab = 'config'">
              前往部署与服务器配置
            </el-button>
          </el-alert>
          <el-alert
            v-else-if="config && !githubConfigured"
            class="ops-alert"
            type="info"
            :closable="false"
            show-icon
            title="尚未配置 GitHub 集成，无法查询流水线。请先在「部署与服务器」页签填写 owner / repo / Token 并同步到 GitHub Secrets。"
          >
            <el-button v-if="canConfig" link type="primary" @click="activeTab = 'config'">
              前往部署与服务器配置
            </el-button>
          </el-alert>

          <div class="filter-bar">
            <el-select v-model="workflowFilter">
              <el-option label="全部工作流" value="all" />
              <el-option label="CI/CD（ci-cd.yml）" value="ci-cd" />
              <el-option label="运维操作（ops.yml）" value="ops" />
            </el-select>
            <el-select v-model="statusFilter">
              <el-option label="全部状态" value="all" />
              <el-option label="排队中" value="queued" />
              <el-option label="运行中" value="in_progress" />
              <el-option label="已完成" value="completed" />
            </el-select>
            <el-input
              v-model="branchFilter"
              placeholder="分支，如 main"
              clearable
              :prefix-icon="Search"
              @keyup.enter="handleRunSearch"
            />
            <el-button type="primary" :icon="Search" @click="handleRunSearch">查询</el-button>
            <el-button @click="handleRunReset">重置</el-button>
            <el-button
              v-if="canRun"
              type="primary"
              :icon="VideoPlay"
              :disabled="!githubConfigured"
              @click="openTrigger"
            >
              触发 CI/CD
            </el-button>
          </div>

          <el-table v-loading="runsLoading" :data="runs" row-key="id" stripe>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="statusTag(row)" size="small" effect="plain">
                  {{ statusLabel(row) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="运行" min-width="200">
              <template #default="{ row }">
                <p class="run-title">
                  #{{ row.run_number ?? row.id }} {{ row.display_title || row.name }}
                </p>
                <p class="run-sub">{{ row.workflow_path || row.name }}</p>
              </template>
            </el-table-column>
            <el-table-column label="分支 / 提交" min-width="150">
              <template #default="{ row }">
                <span>{{ row.head_branch || '-' }}</span>
                <span class="run-sub"> · {{ shortSha(row.head_sha) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="事件" width="140">
              <template #default="{ row }">{{ row.event || '-' }}</template>
            </el-table-column>
            <el-table-column label="触发人" width="110">
              <template #default="{ row }">{{ row.actor || '-' }}</template>
            </el-table-column>
            <el-table-column label="创建时间" width="170">
              <template #default="{ row }">
                {{ row.created_at ? formatDateTime(row.created_at) : '-' }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="220" fixed="right">
              <template #default="{ row }">
                <div class="table-actions">
                  <el-button link type="primary" size="small" @click="openDetail(row)"
                    >详情</el-button
                  >
                  <el-button
                    v-if="canRun"
                    link
                    type="warning"
                    size="small"
                    @click="handleRerun(row, true)"
                  >
                    重跑失败
                  </el-button>
                  <el-button
                    v-if="row.html_url"
                    link
                    type="primary"
                    size="small"
                    tag="a"
                    :href="row.html_url"
                    target="_blank"
                    rel="noopener"
                  >
                    GitHub
                  </el-button>
                </div>
              </template>
            </el-table-column>
          </el-table>

          <div class="pagination-bar">
            <el-pagination
              v-model:current-page="runPage.page"
              v-model:page-size="runPage.perPage"
              :total="runTotal"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              background
              @size-change="handleRunSearch"
              @current-change="loadRuns()"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="部署与服务器" name="config">
          <div v-loading="configLoading">
            <el-alert
              class="ops-alert"
              type="info"
              :closable="false"
              show-icon
              title="敏感字段（GitHub Token、SSH 私钥/密码、SMTP 密码）只写不读，保存时使用 OPS_SECRET_KEY 加密存储；留空表示保持原值。"
            />

            <el-form label-width="150px" class="ops-form">
              <h4>GitHub 集成</h4>
              <el-form-item label="Owner / Repo">
                <div class="inline-fields">
                  <el-input
                    v-model="form.github_owner"
                    placeholder="GitHub 用户名/组织"
                    :disabled="!canConfig"
                  />
                  <el-input
                    v-model="form.github_repo"
                    placeholder="仓库名"
                    :disabled="!canConfig"
                  />
                </div>
              </el-form-item>
              <el-form-item label="工作流文件 / 分支">
                <div class="inline-fields">
                  <el-input
                    v-model="form.github_workflow"
                    placeholder="ci-cd.yml"
                    :disabled="!canConfig"
                  />
                  <el-input
                    v-model="form.github_branch"
                    placeholder="main"
                    :disabled="!canConfig"
                  />
                </div>
              </el-form-item>
              <el-form-item label="GitHub Token">
                <el-input
                  v-model="secrets.github_token"
                  type="password"
                  show-password
                  :disabled="!canConfig || secrets.clearGithubToken"
                  :placeholder="
                    config?.has_github_token ? '已配置，留空保持不变' : '请输入 fine-grained PAT'
                  "
                />
                <el-checkbox
                  v-if="config?.has_github_token && canConfig"
                  v-model="secrets.clearGithubToken"
                  class="clear-check"
                >
                  清空已保存的 Token
                </el-checkbox>
              </el-form-item>

              <h4>部署目标</h4>
              <el-form-item label="主机 / 端口 / 用户">
                <div class="inline-fields">
                  <el-input
                    v-model="form.deploy_host"
                    placeholder="服务器 IP 或域名"
                    :disabled="!canConfig"
                  />
                  <el-input-number
                    v-model="form.deploy_port"
                    :min="1"
                    :max="65535"
                    controls-position="right"
                    :disabled="!canConfig"
                  />
                  <el-input v-model="form.deploy_user" placeholder="root" :disabled="!canConfig" />
                </div>
              </el-form-item>
              <el-form-item label="认证方式">
                <el-radio-group v-model="form.deploy_auth_type" :disabled="!canConfig">
                  <el-radio value="key">SSH 密钥（推荐）</el-radio>
                  <el-radio value="password">SSH 密码</el-radio>
                </el-radio-group>
              </el-form-item>
              <el-form-item v-if="form.deploy_auth_type === 'key'" label="SSH 私钥">
                <el-input
                  v-model="secrets.deploy_ssh_key"
                  type="textarea"
                  :rows="4"
                  :disabled="!canConfig || secrets.clearSshKey"
                  :placeholder="
                    config?.has_ssh_key ? '已配置，留空保持不变' : '粘贴未设置口令的 OpenSSH 私钥'
                  "
                />
                <el-checkbox
                  v-if="config?.has_ssh_key && canConfig"
                  v-model="secrets.clearSshKey"
                  class="clear-check"
                >
                  清空已保存的私钥
                </el-checkbox>
                <div v-if="config?.ssh_public_key" class="public-key">
                  <span class="public-key__label">对应公钥（需加入服务器 authorized_keys）：</span>
                  <el-input :model-value="config.ssh_public_key" readonly>
                    <template #append>
                      <el-button :icon="CopyDocument" @click="copyPublicKey">复制</el-button>
                    </template>
                  </el-input>
                </div>
              </el-form-item>
              <el-form-item v-else label="SSH 密码">
                <el-input
                  v-model="secrets.deploy_ssh_password"
                  type="password"
                  show-password
                  :disabled="!canConfig || secrets.clearSshPassword"
                  :placeholder="
                    config?.has_ssh_password ? '已配置，留空保持不变' : '请输入服务器登录密码'
                  "
                />
                <el-checkbox
                  v-if="config?.has_ssh_password && canConfig"
                  v-model="secrets.clearSshPassword"
                  class="clear-check"
                >
                  清空已保存的密码
                </el-checkbox>
              </el-form-item>
              <el-form-item label="部署目录 / 前端目录">
                <div class="inline-fields">
                  <el-input v-model="form.deploy_dir" :disabled="!canConfig" />
                  <el-input v-model="form.web_root" :disabled="!canConfig" />
                </div>
              </el-form-item>
              <el-form-item label="公网地址">
                <el-input
                  v-model="form.public_url"
                  placeholder="http://服务器地址"
                  :disabled="!canConfig"
                />
              </el-form-item>

              <h4>邮件（SMTP）配置</h4>
              <el-form-item label="邮件后端">
                <el-radio-group v-model="form.email_backend" :disabled="!canConfig">
                  <el-radio value="console">console（只记日志）</el-radio>
                  <el-radio value="smtp">smtp（真实发信）</el-radio>
                </el-radio-group>
              </el-form-item>
              <el-form-item label="SMTP 主机 / 端口">
                <div class="inline-fields">
                  <el-input
                    v-model="form.smtp_host"
                    placeholder="smtp.example.com"
                    :disabled="!canConfig"
                  />
                  <el-input-number
                    v-model="form.smtp_port"
                    :min="1"
                    :max="65535"
                    controls-position="right"
                    :disabled="!canConfig"
                  />
                </div>
              </el-form-item>
              <el-form-item label="SMTP 用户名">
                <el-input v-model="form.smtp_username" :disabled="!canConfig" />
              </el-form-item>
              <el-form-item label="SMTP 密码">
                <el-input
                  v-model="secrets.smtp_password"
                  type="password"
                  show-password
                  :disabled="!canConfig || secrets.clearSmtpPassword"
                  :placeholder="
                    config?.has_smtp_password ? '已配置，留空保持不变' : '邮箱授权码或密码'
                  "
                />
                <el-checkbox
                  v-if="config?.has_smtp_password && canConfig"
                  v-model="secrets.clearSmtpPassword"
                  class="clear-check"
                >
                  清空已保存的密码
                </el-checkbox>
              </el-form-item>
              <el-form-item label="发件人地址 / 名称">
                <div class="inline-fields">
                  <el-input
                    v-model="form.smtp_from"
                    placeholder="noreply@example.com"
                    :disabled="!canConfig"
                  />
                  <el-input v-model="form.smtp_from_name" :disabled="!canConfig" />
                </div>
              </el-form-item>
              <el-form-item label="TLS 设置">
                <div class="inline-fields">
                  <el-checkbox v-model="form.smtp_start_tls" :disabled="!canConfig">
                    STARTTLS（587 端口）
                  </el-checkbox>
                  <el-checkbox v-model="form.smtp_use_tls" :disabled="!canConfig">
                    隐式 TLS（465 端口）
                  </el-checkbox>
                  <el-input-number
                    v-model="form.smtp_timeout"
                    :min="1"
                    :max="120"
                    controls-position="right"
                    :disabled="!canConfig"
                  />
                </div>
              </el-form-item>

              <h4>CORS 允许来源</h4>
              <el-form-item label="CORS_ORIGINS">
                <el-input
                  v-model="corsText"
                  type="textarea"
                  :rows="3"
                  placeholder="每行一个来源，例如 http://8.146.233.132"
                  :disabled="!canConfig"
                />
              </el-form-item>
            </el-form>

            <div v-if="config" class="ops-status">
              <div>
                最近同步：
                <el-tag
                  v-if="config.last_sync_status"
                  :type="config.last_sync_status === 'success' ? 'success' : 'danger'"
                  size="small"
                  effect="plain"
                >
                  {{ config.last_sync_status === 'success' ? '成功' : '失败' }}
                </el-tag>
                <span v-else class="muted-text">尚未同步</span>
                <span v-if="config.last_sync_at" class="muted-text">
                  （{{ formatDateTime(config.last_sync_at) }}）
                </span>
                <span v-if="config.last_sync_message" class="sync-message">
                  {{ config.last_sync_message }}
                </span>
              </div>
              <div class="run-links">
                <template v-if="config.last_test_run_id">
                  <el-link
                    v-if="githubRunUrl(config.last_test_run_id)"
                    type="primary"
                    :href="githubRunUrl(config.last_test_run_id) ?? undefined"
                    target="_blank"
                  >
                    最近测试连接运行 #{{ config.last_test_run_id }}
                  </el-link>
                </template>
                <template v-if="config.last_apply_run_id">
                  <el-link
                    v-if="githubRunUrl(config.last_apply_run_id)"
                    type="primary"
                    :href="githubRunUrl(config.last_apply_run_id) ?? undefined"
                    target="_blank"
                  >
                    最近应用配置运行 #{{ config.last_apply_run_id }}
                  </el-link>
                </template>
              </div>
            </div>

            <div class="ops-actions">
              <el-button v-if="canConfig" type="primary" :loading="saving" @click="saveConfig()">
                保存配置
              </el-button>
              <el-button v-if="canConfig" :loading="syncing" @click="handleSyncSecrets">
                同步到 GitHub Secrets
              </el-button>
              <el-button
                v-if="canRun"
                :loading="opsActionLoading"
                @click="handleOpsAction('test-connection')"
              >
                测试服务器连接
              </el-button>
              <el-button
                v-if="canRun"
                :loading="opsActionLoading"
                @click="handleOpsAction('apply-env')"
              >
                应用服务器配置
              </el-button>
              <el-button v-if="canRun" type="danger" @click="handleDeployNow">立即部署</el-button>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="部署历史" name="history">
          <el-alert
            v-if="deployError"
            class="ops-alert"
            type="warning"
            :closable="false"
            show-icon
            :title="deployError"
          />
          <el-alert
            v-else-if="config && !githubConfigured"
            class="ops-alert"
            type="info"
            :closable="false"
            show-icon
            title="GitHub 集成未配置时无法自动同步线上部署与运行状态，仅显示站内已记录的部署/回滚。"
          />
          <div class="filter-bar">
            <el-button
              type="primary"
              :icon="Refresh"
              :loading="deployLoading"
              @click="loadDeployments"
            >
              刷新
            </el-button>
            <el-button @click="handleDeploySearch">第一页</el-button>
          </div>
          <el-table v-loading="deployLoading" :data="deployments" row-key="id" stripe>
            <el-table-column label="时间" width="170">
              <template #default="{ row }">
                {{ row.created_at ? formatDateTime(row.created_at) : '-' }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="92">
              <template #default="{ row }">
                <el-tag
                  :type="row.action === 'rollback' ? 'warning' : 'primary'"
                  size="small"
                  effect="plain"
                >
                  {{ row.action === 'rollback' ? '回滚' : '部署' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="版本 / 提交" min-width="220">
              <template #default="{ row }">
                <p class="run-title">{{ row.image_tag || '-' }}</p>
                <p class="run-sub">
                  {{ row.branch || '-' }} · {{ shortSha(row.commit_sha || '') }}
                  <template v-if="row.commit_title"> · {{ row.commit_title }}</template>
                </p>
                <p v-if="row.note" class="run-sub">说明：{{ row.note }}</p>
              </template>
            </el-table-column>
            <el-table-column label="触发方式" width="100">
              <template #default="{ row }">
                {{ TRIGGER_LABELS[row.trigger] ?? row.trigger }}
              </template>
            </el-table-column>
            <el-table-column label="操作人" width="110">
              <template #default="{ row }">
                {{ row.operator_username || '自动' }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="deployStatusTag(row.status)" size="small" effect="plain">
                  {{ deployStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="170" fixed="right">
              <template #default="{ row }">
                <div class="table-actions">
                  <el-button
                    v-if="canRun && row.status === 'success' && row.image_tag"
                    link
                    type="warning"
                    size="small"
                    :loading="rollingBackId === row.id"
                    @click="handleRollback(row)"
                  >
                    回滚
                  </el-button>
                  <el-button
                    v-if="deployGithubUrl(row)"
                    link
                    type="primary"
                    size="small"
                    tag="a"
                    :href="deployGithubUrl(row) ?? undefined"
                    target="_blank"
                    rel="noopener"
                  >
                    GitHub
                  </el-button>
                </div>
              </template>
            </el-table-column>
          </el-table>
          <div class="pagination-bar">
            <el-pagination
              v-model:current-page="deployPage.page"
              v-model:page-size="deployPage.pageSize"
              :total="deployTotal"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              background
              @size-change="handleDeploySearch"
              @current-change="loadDeployments()"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </section>

    <el-dialog
      v-model="triggerVisible"
      title="触发 CI/CD 流水线"
      width="460px"
      :close-on-click-modal="false"
    >
      <el-form label-width="110px">
        <el-form-item label="分支">
          <el-input v-model="triggerForm.branch" placeholder="main" />
        </el-form-item>
        <el-form-item label="部署">
          <el-checkbox v-model="triggerForm.deploy">
            构建镜像后自动部署到生产服务器（deploy=true）
          </el-checkbox>
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input
            v-model="triggerForm.note"
            maxlength="255"
            placeholder="可选，会记录到部署历史"
            show-word-limit
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="triggerVisible = false">取消</el-button>
        <el-button type="primary" :loading="triggerSaving" @click="handleTriggerSubmit">
          触发
        </el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="流水线运行详情" size="560px" destroy-on-close>
      <div v-loading="detailLoading">
        <el-alert
          v-if="detailRun"
          class="ops-alert"
          type="info"
          :closable="false"
          show-icon
          :title="`#${detailRun.run_number ?? detailRun.id} ${detailRun.display_title || detailRun.name}`"
        />
        <div v-if="detailJobs.length === 0 && !detailLoading" class="muted-text">暂无作业信息</div>
        <div v-for="job in detailJobs" :key="job.id" class="job-card">
          <div class="job-card__header">
            <span class="job-card__name">{{ job.name }}</span>
            <el-tag :type="conclusionTag(job.conclusion)" size="small" effect="plain">
              {{ job.conclusion || job.status }}
            </el-tag>
          </div>
          <el-table :data="job.steps" size="small" row-key="number">
            <el-table-column prop="name" label="步骤" min-width="180" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="conclusionTag(row.conclusion)" size="small" effect="plain">
                  {{ row.conclusion || row.status }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </div>
        <div v-if="detailRun?.html_url" class="detail-link">
          <el-link type="primary" :href="detailRun.html_url" target="_blank" rel="noopener">
            在 GitHub 查看完整日志
          </el-link>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.ops-alert {
  margin-bottom: 14px;
}

.ops-form h4 {
  margin: 18px 0 12px;
  font-size: 14px;
  font-weight: 600;
}

.inline-fields {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  width: 100%;
}

.inline-fields > .el-input,
.inline-fields > .el-input-number {
  flex: 1 1 160px;
  min-width: 140px;
}

.clear-check {
  margin-top: 4px;
}

.public-key {
  width: 100%;
  margin-top: 8px;
}

.public-key__label {
  display: block;
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--app-text-secondary);
}

.run-title {
  margin: 0;
  font-weight: 500;
}

.run-sub {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--app-text-secondary);
}

.table-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}

.ops-status {
  padding: 10px 12px;
  margin: 8px 0 14px;
  font-size: 13px;
  line-height: 1.8;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 6px;
}

.sync-message {
  display: block;
  font-size: 12px;
  color: var(--app-text-secondary);
  word-break: break-all;
}

.run-links {
  display: flex;
  gap: 16px;
}

.ops-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.job-card {
  padding: 12px;
  margin-bottom: 12px;
  border: 1px solid var(--app-border);
  border-radius: 6px;
}

.job-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.job-card__name {
  font-size: 13px;
  font-weight: 600;
}

.detail-link {
  margin-top: 12px;
}
</style>
