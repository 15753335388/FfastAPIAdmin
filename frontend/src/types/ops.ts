export interface OpsConfig {
  github_owner: string | null
  github_repo: string | null
  github_workflow: string
  github_branch: string
  has_github_token: boolean

  deploy_host: string | null
  deploy_port: number
  deploy_user: string | null
  deploy_auth_type: 'key' | 'password'
  has_ssh_key: boolean
  has_ssh_password: boolean
  ssh_public_key: string | null
  deploy_dir: string
  web_root: string
  public_url: string | null

  email_backend: 'console' | 'smtp'
  smtp_host: string | null
  smtp_port: number
  smtp_username: string | null
  has_smtp_password: boolean
  smtp_from: string | null
  smtp_from_name: string
  smtp_use_tls: boolean
  smtp_start_tls: boolean
  smtp_timeout: number
  cors_origins: string[]

  last_sync_at: string | null
  last_sync_status: string | null
  last_sync_message: string | null
  last_test_run_id: number | null
  last_apply_run_id: number | null
  updated_by_username: string | null
  updated_at: string | null
}

export interface OpsConfigUpdate {
  github_owner?: string | null
  github_repo?: string | null
  github_workflow?: string | null
  github_branch?: string | null
  github_token?: string
  clear_github_token?: boolean

  deploy_host?: string | null
  deploy_port?: number
  deploy_user?: string | null
  deploy_auth_type?: 'key' | 'password'
  deploy_ssh_key?: string
  deploy_ssh_password?: string
  clear_deploy_ssh_key?: boolean
  clear_deploy_ssh_password?: boolean
  deploy_dir?: string
  web_root?: string
  public_url?: string | null

  email_backend?: 'console' | 'smtp'
  smtp_host?: string | null
  smtp_port?: number
  smtp_username?: string | null
  smtp_password?: string
  clear_smtp_password?: boolean
  smtp_from?: string | null
  smtp_from_name?: string
  smtp_use_tls?: boolean
  smtp_start_tls?: boolean
  smtp_timeout?: number
  cors_origins?: string[]
}

export interface OpsSyncResult {
  synced: string[]
  message: string
}

export interface PipelineRun {
  id: number
  run_number: number | null
  name: string
  workflow_path: string | null
  event: string | null
  head_branch: string | null
  head_sha: string
  display_title: string | null
  status: string | null
  conclusion: string | null
  html_url: string | null
  created_at: string | null
  updated_at: string | null
  actor: string | null
}

export interface PipelineRunPage {
  total: number
  items: PipelineRun[]
}

export interface PipelineStep {
  number: number | null
  name: string
  status: string | null
  conclusion: string | null
  started_at: string | null
  completed_at: string | null
}

export interface PipelineJob {
  id: number
  name: string
  status: string | null
  conclusion: string | null
  started_at: string | null
  completed_at: string | null
  html_url: string | null
  steps: PipelineStep[]
}

export interface PipelineRunDetail {
  run_id: number
  jobs: PipelineJob[]
}

export interface PipelineRunQuery {
  workflow?: 'ci-cd' | 'ops'
  branch?: string
  status?: string
  page?: number
  per_page?: number
}

export interface PipelineTriggerPayload {
  workflow: 'ci-cd' | 'ops'
  ref?: string
  deploy?: boolean
  operation?: 'test-connection' | 'apply-env'
}

export interface PipelineTriggerResult {
  message: string
  run_id: number | null
  html_url: string | null
}
