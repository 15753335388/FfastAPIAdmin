"""运维发布中心请求/响应模型。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AuthType = Literal["key", "password"]
WorkflowKey = Literal["ci-cd", "ops"]
OpsOperation = Literal["test-connection", "apply-env"]


def _strip_optional(value: object) -> object:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _strip_required(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


class OpsConfigUpdate(BaseModel):
    """局部更新运维配置；敏感字段 write-only，传空/不传保持不变，clear_* 显式清空。"""

    github_owner: str | None = Field(default=None, max_length=100)
    github_repo: str | None = Field(default=None, max_length=100)
    github_workflow: str | None = Field(default=None, max_length=100)
    github_branch: str | None = Field(default=None, max_length=100)
    github_token: str | None = Field(default=None, max_length=500)
    clear_github_token: bool = False

    deploy_host: str | None = Field(default=None, max_length=255)
    deploy_port: int | None = Field(default=None, ge=1, le=65535)
    deploy_user: str | None = Field(default=None, max_length=100)
    deploy_auth_type: AuthType | None = None
    deploy_ssh_key: str | None = None
    deploy_ssh_password: str | None = Field(default=None, max_length=500)
    clear_deploy_ssh_key: bool = False
    clear_deploy_ssh_password: bool = False
    deploy_dir: str | None = Field(default=None, max_length=255)
    web_root: str | None = Field(default=None, max_length=255)
    public_url: str | None = Field(default=None, max_length=255)

    email_backend: Literal["console", "smtp"] | None = None
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=255)
    smtp_password: str | None = Field(default=None, max_length=500)
    clear_smtp_password: bool = False
    smtp_from: str | None = Field(default=None, max_length=255)
    smtp_from_name: str | None = Field(default=None, max_length=100)
    smtp_use_tls: bool | None = None
    smtp_start_tls: bool | None = None
    smtp_timeout: int | None = Field(default=None, ge=1, le=120)
    cors_origins: list[str] | None = None

    @field_validator(
        "github_owner",
        "github_repo",
        "github_workflow",
        "github_branch",
        "deploy_host",
        "deploy_user",
        "deploy_dir",
        "web_root",
        "public_url",
        "smtp_host",
        "smtp_username",
        "smtp_from",
        "smtp_from_name",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("github_token", "deploy_ssh_password", "smtp_password", mode="before")
    @classmethod
    def normalize_secret(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("deploy_ssh_key", mode="before")
    @classmethod
    def normalize_ssh_key(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("github_workflow")
    @classmethod
    def check_workflow(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "/" in value or "\\" in value or not value.endswith((".yml", ".yaml")):
            raise ValueError("workflow 文件必须是 .yml/.yaml 文件名")
        return value

    @field_validator("cors_origins")
    @classmethod
    def check_cors_origins(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip().rstrip("/") for item in value if item.strip()]
        for item in cleaned:
            if item == "*" or not item.startswith(("http://", "https://")):
                raise ValueError("CORS 来源必须是 http:// 或 https:// 开头，且不允许 *")
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def check_tls(self) -> "OpsConfigUpdate":
        if self.smtp_use_tls is True and self.smtp_start_tls is True:
            raise ValueError("SMTP_USE_TLS 与 SMTP_START_TLS 不能同时开启")
        return self


class OpsConfigOut(BaseModel):
    """脱敏后的运维配置；敏感字段只返回是否已配置。"""

    github_owner: str | None
    github_repo: str | None
    github_workflow: str
    github_branch: str
    has_github_token: bool

    deploy_host: str | None
    deploy_port: int
    deploy_user: str | None
    deploy_auth_type: str
    has_ssh_key: bool
    has_ssh_password: bool
    ssh_public_key: str | None
    deploy_dir: str
    web_root: str
    public_url: str | None

    email_backend: str
    smtp_host: str | None
    smtp_port: int
    smtp_username: str | None
    has_smtp_password: bool
    smtp_from: str | None
    smtp_from_name: str
    smtp_use_tls: bool
    smtp_start_tls: bool
    smtp_timeout: int
    cors_origins: list[str]

    last_sync_at: datetime | None
    last_sync_status: str | None
    last_sync_message: str | None
    last_test_run_id: int | None
    last_apply_run_id: int | None
    updated_by_username: str | None
    updated_at: datetime | None


class OpsSyncResult(BaseModel):
    synced: list[str]
    message: str


class PipelineRunOut(BaseModel):
    id: int
    run_number: int | None = None
    name: str = ""
    workflow_path: str | None = None
    event: str | None = None
    head_branch: str | None = None
    head_sha: str = ""
    display_title: str | None = None
    status: str | None = None
    conclusion: str | None = None
    html_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    actor: str | None = None


class PipelineRunPage(BaseModel):
    total: int
    items: list[PipelineRunOut]


class PipelineStepOut(BaseModel):
    number: int | None = None
    name: str
    status: str | None = None
    conclusion: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class PipelineJobOut(BaseModel):
    id: int
    name: str
    status: str | None = None
    conclusion: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    html_url: str | None = None
    steps: list[PipelineStepOut] = Field(default_factory=list)


class PipelineRunDetailOut(BaseModel):
    run_id: int
    jobs: list[PipelineJobOut]


class PipelineTriggerRequest(BaseModel):
    workflow: WorkflowKey = "ci-cd"
    ref: str | None = Field(default=None, max_length=100)
    deploy: bool = False
    operation: OpsOperation | None = None
    note: str | None = Field(default=None, max_length=255)

    @field_validator("ref", "note", mode="before")
    @classmethod
    def normalize_ref(cls, value: object) -> object:
        return _strip_optional(value)

    @model_validator(mode="after")
    def check_operation(self) -> "PipelineTriggerRequest":
        if self.workflow == "ops" and self.operation is None:
            raise ValueError("运维流水线必须指定 operation")
        return self


class PipelineTriggerOut(BaseModel):
    message: str
    run_id: int | None = None
    html_url: str | None = None


class PipelineRerunRequest(BaseModel):
    failed_only: bool = True


class RollbackRequest(BaseModel):
    """回滚请求：可选回滚原因。"""

    note: str | None = Field(default=None, max_length=255)

    @field_validator("note", mode="before")
    @classmethod
    def normalize_note(cls, value: object) -> object:
        return _strip_optional(value)


class DeployRecordOut(BaseModel):
    """部署/回滚历史记录；operator_username 为不可变快照。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    trigger: str
    workflow_run_id: int | None
    image_repo: str | None
    image_tag: str | None
    branch: str | None
    commit_sha: str | None
    commit_title: str | None
    note: str
    status: str
    operator_id: int | None
    operator_username: str | None
    source_record_id: int | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DeployHistoryPage(BaseModel):
    total: int
    items: list[DeployRecordOut]
