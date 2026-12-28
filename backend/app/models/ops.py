"""运维发布配置模型：GitHub 集成、部署目标与服务器白名单配置。

敏感字段（Token、SSH 私钥/密码、SMTP 密码）只保存 Fernet 密文；
配置为单行记录，无记录时使用默认值。
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class OpsConfig(TimestampMixin, Base):
    """sys_ops_config：运维发布中心唯一配置行。"""

    __tablename__ = "sys_ops_config"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    # GitHub 集成
    github_owner: Mapped[str | None] = mapped_column(String(100), nullable=True)
    github_repo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    github_workflow: Mapped[str] = mapped_column(String(100), nullable=False, default="ci-cd.yml")
    github_branch: Mapped[str] = mapped_column(String(100), nullable=False, default="main")
    github_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 部署目标
    deploy_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deploy_port: Mapped[int] = mapped_column(Integer, nullable=False, default=22)
    deploy_user: Mapped[str | None] = mapped_column(String(100), nullable=True)
    deploy_auth_type: Mapped[str] = mapped_column(String(20), nullable=False, default="key")
    deploy_ssh_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    deploy_ssh_password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    deploy_dir: Mapped[str] = mapped_column(
        String(255), nullable=False, default="/opt/fastapi-admin/deploy"
    )
    web_root: Mapped[str] = mapped_column(
        String(255), nullable=False, default="/var/www/fastapi-admin"
    )
    public_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # 服务器白名单配置：邮件与 CORS
    email_backend: Mapped[str] = mapped_column(String(20), nullable=False, default="console")
    smtp_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_port: Mapped[int] = mapped_column(Integer, nullable=False, default=587)
    smtp_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    smtp_from: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_from_name: Mapped[str] = mapped_column(
        String(100), nullable=False, default="FastAPI Admin"
    )
    smtp_use_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    smtp_start_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    smtp_timeout: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    cors_origins: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 操作状态与审计快照
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_sync_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_test_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_apply_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    updated_by_username: Mapped[str | None] = mapped_column(String(50), nullable=True)


class DeployRecord(TimestampMixin, Base):
    """sys_deploy_record：部署/回滚历史记录（含自动同步的 main 推送部署）。"""

    __tablename__ = "sys_deploy_record"
    __table_args__ = (
        Index("ix_sys_deploy_record_workflow_run_id", "workflow_run_id"),
        Index("ix_sys_deploy_record_status", "status"),
        Index("ix_sys_deploy_record_created_at", "created_at"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False, default="deploy")
    trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    workflow_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    image_repo: Mapped[str | None] = mapped_column(String(255), nullable=True)
    image_tag: Mapped[str | None] = mapped_column(String(128), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    commit_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    operator_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    operator_username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
