"""运维发布路由：GitHub Actions 流水线代理与脱敏运维配置管理。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import CurrentUser, OpsServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse
from app.schemas.ops import (
    DeployHistoryPage,
    DeployRecordOut,
    OpsConfigOut,
    OpsConfigUpdate,
    OpsSyncResult,
    PipelineRerunRequest,
    PipelineRunDetailOut,
    PipelineRunPage,
    PipelineTriggerOut,
    PipelineTriggerRequest,
    RollbackRequest,
)

router = APIRouter(prefix="/ops", tags=["运维发布"])


@router.get("/config", response_model=ApiResponse[OpsConfigOut], summary="运维配置（脱敏）")
async def get_ops_config(
    request: Request,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_READ)),
) -> ApiResponse[OpsConfigOut]:
    return success(await service.get_config(), request)


@router.patch("/config", response_model=ApiResponse[OpsConfigOut], summary="更新运维配置")
async def update_ops_config(
    request: Request,
    payload: OpsConfigUpdate,
    actor: CurrentUser,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_CONFIG)),
) -> ApiResponse[OpsConfigOut]:
    return success(await service.update_config(payload, actor), request, message="配置已保存")


@router.post(
    "/config/sync-secrets",
    response_model=ApiResponse[OpsSyncResult],
    summary="同步到 GitHub Secrets",
)
async def sync_ops_secrets(
    request: Request,
    actor: CurrentUser,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_CONFIG)),
) -> ApiResponse[OpsSyncResult]:
    return success(await service.sync_secrets(actor), request, message="已同步")


@router.get(
    "/pipeline/runs",
    response_model=ApiResponse[PipelineRunPage],
    summary="流水线运行列表",
)
async def list_pipeline_runs(
    request: Request,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_READ)),
    workflow: Annotated[str | None, Query(pattern="^(ci-cd|ops)$")] = None,
    branch: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=30)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PipelineRunPage]:
    data = await service.list_runs(
        workflow=workflow, branch=branch, status=status, page=page, per_page=per_page
    )
    return success(data, request)


@router.get(
    "/pipeline/runs/{run_id}",
    response_model=ApiResponse[PipelineRunDetailOut],
    summary="流水线运行详情（作业与步骤）",
)
async def get_pipeline_run_detail(
    request: Request,
    run_id: Annotated[int, Path(ge=1)],
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_READ)),
) -> ApiResponse[PipelineRunDetailOut]:
    return success(await service.get_run_detail(run_id), request)


@router.post(
    "/pipeline/runs",
    response_model=ApiResponse[PipelineTriggerOut],
    summary="触发流水线",
)
async def trigger_pipeline(
    request: Request,
    payload: PipelineTriggerRequest,
    actor: CurrentUser,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_RUN)),
) -> ApiResponse[PipelineTriggerOut]:
    return success(await service.trigger(payload, actor), request, message="已触发")


@router.post(
    "/pipeline/runs/{run_id}/rerun",
    response_model=ApiResponse[None],
    summary="重跑流水线",
)
async def rerun_pipeline(
    request: Request,
    run_id: Annotated[int, Path(ge=1)],
    payload: PipelineRerunRequest,
    actor: CurrentUser,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_RUN)),
) -> ApiResponse[None]:
    message = await service.rerun(run_id, payload, actor)
    return success(None, request, message=message)


@router.get(
    "/deployments",
    response_model=ApiResponse[DeployHistoryPage],
    summary="部署历史",
)
async def list_deployments(
    request: Request,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_READ)),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[DeployHistoryPage]:
    data = await service.list_deployments(page=page, page_size=page_size)
    return success(data, request)


@router.post(
    "/deployments/{record_id}/rollback",
    response_model=ApiResponse[DeployRecordOut],
    summary="回滚到指定部署镜像",
)
async def rollback_deployment(
    request: Request,
    record_id: Annotated[int, Path(ge=1)],
    payload: RollbackRequest,
    actor: CurrentUser,
    service: OpsServiceDep,
    _: None = Depends(require_permissions(Perm.OPS_RUN)),
) -> ApiResponse[DeployRecordOut]:
    record = await service.rollback(record_id, payload, actor)
    return success(record, request, message="已触发回滚")
