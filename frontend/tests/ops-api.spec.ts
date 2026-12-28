import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import {
  getOpsConfig,
  listDeployments,
  listPipelineRuns,
  rerunPipeline,
  rollbackDeployment,
  syncOpsSecrets,
  triggerPipeline,
  updateOpsConfig,
} from '@/api/ops'

const opsConfig = {
  github_owner: 'owner',
  github_repo: 'repo',
  github_workflow: 'ci-cd.yml',
  github_branch: 'main',
  has_github_token: true,
  deploy_host: '8.8.8.8',
  deploy_port: 22,
  deploy_user: 'root',
  deploy_auth_type: 'key',
  has_ssh_key: true,
  has_ssh_password: false,
  ssh_public_key: 'ssh-ed25519 AAAA',
  deploy_dir: '/opt/fastapi-admin/deploy',
  web_root: '/var/www/fastapi-admin',
  public_url: 'http://8.8.8.8',
  email_backend: 'console',
  smtp_host: null,
  smtp_port: 587,
  smtp_username: null,
  has_smtp_password: false,
  smtp_from: null,
  smtp_from_name: 'FastAPI Admin',
  smtp_use_tls: false,
  smtp_start_tls: true,
  smtp_timeout: 15,
  cors_origins: ['http://localhost:5173'],
  last_sync_at: null,
  last_sync_status: null,
  last_sync_message: null,
  last_test_run_id: null,
  last_apply_run_id: null,
  updated_by_username: null,
  updated_at: null,
}

describe('ops api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('读取与更新运维配置', async () => {
    httpMock.onGet('/ops/config').reply(200, {
      code: 0,
      message: 'success',
      data: opsConfig,
      request_id: null,
    })
    httpMock.onPatch('/ops/config').reply(200, {
      code: 0,
      message: '配置已保存',
      data: { ...opsConfig, deploy_host: '9.9.9.9' },
      request_id: null,
    })

    const cfg = await getOpsConfig()
    expect(cfg.has_github_token).toBe(true)
    const updated = await updateOpsConfig({ deploy_host: '9.9.9.9', github_token: 'new-token' })
    expect(updated.deploy_host).toBe('9.9.9.9')
    expect(JSON.parse(httpMock.history.patch[0]?.data as string)).toEqual({
      deploy_host: '9.9.9.9',
      github_token: 'new-token',
    })
  })

  it('同步 GitHub Secrets 与触发流水线', async () => {
    httpMock.onPost('/ops/config/sync-secrets').reply(200, {
      code: 0,
      message: '已同步',
      data: { synced: ['DEPLOY_HOST', 'DEPLOY_PORT'], message: '已同步到 GitHub Secrets' },
      request_id: null,
    })
    httpMock.onPost('/ops/pipeline/runs').reply(200, {
      code: 0,
      message: '已触发',
      data: { message: '已触发 CI/CD 流水线', run_id: 100, html_url: null },
      request_id: null,
    })

    const syncResult = await syncOpsSecrets()
    expect(syncResult.synced).toEqual(['DEPLOY_HOST', 'DEPLOY_PORT'])

    const triggerResult = await triggerPipeline({ workflow: 'ci-cd', deploy: true, ref: 'main' })
    expect(triggerResult.run_id).toBe(100)
    expect(httpMock.history.post[1]?.url).toBe('/ops/pipeline/runs')
    expect(JSON.parse(httpMock.history.post[1]?.data as string)).toEqual({
      workflow: 'ci-cd',
      deploy: true,
      ref: 'main',
    })
  })

  it('查询运行列表并重跑', async () => {
    httpMock.onGet('/ops/pipeline/runs').reply(200, {
      code: 0,
      message: 'success',
      data: {
        total: 1,
        items: [
          {
            id: 9001,
            run_number: 12,
            name: 'CI/CD',
            workflow_path: '.github/workflows/ci-cd.yml',
            event: 'workflow_dispatch',
            head_branch: 'main',
            head_sha: 'abcdef1234567',
            display_title: 'deploy',
            status: 'completed',
            conclusion: 'success',
            html_url: 'https://github.com/o/r/actions/runs/9001',
            created_at: '2026-12-28T08:00:00Z',
            updated_at: '2026-12-28T08:01:00Z',
            actor: 'admin',
          },
        ],
      },
      request_id: null,
    })
    httpMock.onPost('/ops/pipeline/runs/9001/rerun').reply(200, {
      code: 0,
      message: '已提交重跑请求',
      data: null,
      request_id: null,
    })

    const runs = await listPipelineRuns({ workflow: 'ci-cd', page: 1, per_page: 20 })
    expect(runs.items[0].id).toBe(9001)
    expect(httpMock.history.get[0]?.params).toEqual({ workflow: 'ci-cd', page: 1, per_page: 20 })

    await rerunPipeline(9001, true)
    expect(JSON.parse(httpMock.history.post[0]?.data as string)).toEqual({ failed_only: true })
  })
})

describe('ops deployment history api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('查询部署历史并支持按页', async () => {
    httpMock.onGet('/ops/deployments').reply(200, {
      code: 0,
      message: 'success',
      data: {
        total: 1,
        items: [
          {
            id: 7,
            action: 'deploy',
            trigger: 'push',
            workflow_run_id: 9002,
            image_repo: 'ghcr.io/owner/fastapi-admin-api',
            image_tag: 'sha-1234567890ab',
            branch: 'main',
            commit_sha: '1234567890abcdef',
            commit_title: 'feat: test',
            note: '',
            status: 'success',
            operator_id: null,
            operator_username: 'owner',
            source_record_id: null,
            started_at: '2026-12-28T08:00:00Z',
            finished_at: '2026-12-28T08:03:00Z',
            created_at: '2026-12-28T08:00:00Z',
            updated_at: '2026-12-28T08:03:00Z',
          },
        ],
      },
      request_id: null,
    })

    const page = await listDeployments({ page: 1, page_size: 20 })
    expect(page.total).toBe(1)
    expect(page.items[0].image_tag).toBe('sha-1234567890ab')
    expect(httpMock.history.get[0]?.params).toEqual({ page: 1, page_size: 20 })
  })

  it('触发回滚提交镜像记录 id 与原因', async () => {
    httpMock.onPost('/ops/deployments/7/rollback').reply(200, {
      code: 0,
      message: '已触发回滚',
      data: {
        id: 8,
        action: 'rollback',
        trigger: 'manual',
        workflow_run_id: 9100,
        image_repo: 'ghcr.io/owner/fastapi-admin-api',
        image_tag: 'sha-1234567890ab',
        branch: 'main',
        commit_sha: '1234567890abcdef',
        commit_title: 'feat: test',
        note: '回滚原因',
        status: 'pending',
        operator_id: 1,
        operator_username: 'root',
        source_record_id: 7,
        started_at: null,
        finished_at: null,
        created_at: '2026-12-28T09:00:00Z',
        updated_at: '2026-12-28T09:00:00Z',
      },
      request_id: null,
    })

    const record = await rollbackDeployment(7, { note: '回滚原因' })
    expect(record.action).toBe('rollback')
    expect(record.image_tag).toBe('sha-1234567890ab')
    expect(JSON.parse(httpMock.history.post[0]?.data as string)).toEqual({ note: '回滚原因' })
  })
})
