import { request } from '@/api/client'
import type {
  OpsConfig,
  OpsConfigUpdate,
  OpsSyncResult,
  PipelineRunDetail,
  PipelineRunPage,
  PipelineRunQuery,
  PipelineTriggerPayload,
  PipelineTriggerResult,
} from '@/types/ops'

export function getOpsConfig(): Promise<OpsConfig> {
  return request<OpsConfig>({ url: '/ops/config', method: 'get' })
}

export function updateOpsConfig(payload: OpsConfigUpdate): Promise<OpsConfig> {
  return request<OpsConfig>({ url: '/ops/config', method: 'patch', data: payload })
}

export function syncOpsSecrets(): Promise<OpsSyncResult> {
  return request<OpsSyncResult>({ url: '/ops/config/sync-secrets', method: 'post' })
}

export function listPipelineRuns(params: PipelineRunQuery): Promise<PipelineRunPage> {
  return request<PipelineRunPage>({ url: '/ops/pipeline/runs', method: 'get', params })
}

export function getPipelineRunDetail(runId: number): Promise<PipelineRunDetail> {
  return request<PipelineRunDetail>({ url: `/ops/pipeline/runs/${runId}`, method: 'get' })
}

export function triggerPipeline(payload: PipelineTriggerPayload): Promise<PipelineTriggerResult> {
  return request<PipelineTriggerResult>({
    url: '/ops/pipeline/runs',
    method: 'post',
    data: payload,
  })
}

export function rerunPipeline(runId: number, failedOnly = true): Promise<null> {
  return request<null>({
    url: `/ops/pipeline/runs/${runId}/rerun`,
    method: 'post',
    data: { failed_only: failedOnly },
  })
}
