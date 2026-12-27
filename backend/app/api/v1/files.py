"""文件管理路由。

上传/下载都经过鉴权，不挂载公开静态目录；下载接口直接返回文件流而非统一
JSON 信封，异常仍由全局处理器转换为统一错误信封。
"""

from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.api.deps import CurrentUser, FileServiceDep, PageDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.file import FileOut, UploadOptionsOut

router = APIRouter(prefix="/files", tags=["文件管理"])

_DOWNLOAD_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, no-store",
}


def _content_disposition(filename: str, disposition: str) -> str:
    """生成兼容 ASCII 与非 ASCII 文件名的 Content-Disposition 头。"""
    fallback = filename.encode("ascii", "ignore").decode().replace('"', "").strip() or "file"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.post(
    "/upload",
    response_model=ApiResponse[FileOut],
    status_code=201,
    summary="上传文件",
)
async def upload_file(
    request: Request,
    file: Annotated[UploadFile, File(description="待上传文件")],
    actor: CurrentUser,
    service: FileServiceDep,
    _: None = Depends(require_permissions(Perm.FILE_UPLOAD)),
    biz_type: Annotated[str, Form(pattern=r"^[a-z][a-z0-9_-]{0,49}$")] = "general",
) -> ApiResponse[FileOut]:
    record = await service.upload(file, actor=actor, biz_type=biz_type)
    return success(
        FileOut.from_record(record, previewable=service.is_previewable(record)),
        request,
        message="created",
    )


@router.get(
    "/upload-options",
    response_model=ApiResponse[UploadOptionsOut],
    summary="上传限制选项",
)
async def get_upload_options(
    request: Request,
    service: FileServiceDep,
    _: None = Depends(require_permissions(Perm.FILE_UPLOAD)),
) -> ApiResponse[UploadOptionsOut]:
    return success(service.upload_options(), request)


@router.get("", response_model=ApiResponse[PageResult[FileOut]], summary="文件列表")
async def list_files(
    request: Request,
    service: FileServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.FILE_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    content_type: Annotated[str | None, Query(max_length=127)] = None,
    biz_type: Annotated[str | None, Query(max_length=50)] = None,
    created_from: Annotated[datetime | None, Query()] = None,
    created_to: Annotated[datetime | None, Query()] = None,
) -> ApiResponse[PageResult[FileOut]]:
    items, total = await service.list_files(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        content_type=content_type,
        biz_type=biz_type,
        created_from=created_from,
        created_to=created_to,
    )
    page_data = PageResult[FileOut](
        items=[
            FileOut.from_record(item, previewable=service.is_previewable(item)) for item in items
        ],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get("/{file_id}", response_model=ApiResponse[FileOut], summary="文件详情")
async def get_file(
    request: Request,
    file_id: Annotated[int, Path(ge=1)],
    service: FileServiceDep,
    _: None = Depends(require_permissions(Perm.FILE_READ)),
) -> ApiResponse[FileOut]:
    record = await service.get_file(file_id)
    return success(
        FileOut.from_record(record, previewable=service.is_previewable(record)),
        request,
    )


@router.get("/{file_id}/download", summary="下载或预览文件")
async def download_file(
    file_id: Annotated[int, Path(ge=1)],
    service: FileServiceDep,
    _: None = Depends(require_permissions(Perm.FILE_READ)),
    inline: Annotated[bool, Query()] = False,
):
    record = await service.prepare_download(file_id, inline=inline)
    disposition = "inline" if inline else "attachment"
    local_path = service.local_path(record)
    if local_path is not None:
        return FileResponse(
            local_path,
            media_type=record.content_type,
            filename=record.original_name,
            content_disposition_type=disposition,
            headers=dict(_DOWNLOAD_HEADERS),
        )
    headers = dict(_DOWNLOAD_HEADERS)
    headers["Content-Disposition"] = _content_disposition(record.original_name, disposition)
    return StreamingResponse(
        service.iter_content(record),
        media_type=record.content_type,
        headers=headers,
    )


@router.delete("/{file_id}", response_model=ApiResponse[None], summary="删除文件")
async def delete_file(
    request: Request,
    file_id: Annotated[int, Path(ge=1)],
    service: FileServiceDep,
    _: None = Depends(require_permissions(Perm.FILE_DELETE)),
) -> ApiResponse[None]:
    await service.delete_file(file_id)
    return success(None, request, message="deleted")
