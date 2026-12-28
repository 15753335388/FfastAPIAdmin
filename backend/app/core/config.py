"""应用配置。

配置来源优先级：进程环境变量 > 项目根目录 .env > 字段默认值。
数据库地址、JWT 密钥等敏感值使用 SecretStr，避免在日志或异常信息中意外输出。
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"

_INSECURE_SECRET_MARKERS = ("replace-with", "changeme", "change-me", "example-secret")

_DEFAULT_ALLOWED_EXTENSIONS = (
    "jpg",
    "jpeg",
    "png",
    "gif",
    "webp",
    "pdf",
    "txt",
    "csv",
    "doc",
    "docx",
    "xls",
    "xlsx",
    "ppt",
    "pptx",
    "zip",
)
_DEFAULT_INLINE_EXTENSIONS = ("jpg", "jpeg", "png", "gif", "webp", "pdf")
# 可被浏览器执行脚本或嵌入外部资源，绝不允许内联预览
_FORBIDDEN_INLINE_EXTENSIONS = frozenset({"svg", "html", "htm", "js", "mjs", "xml", "xhtml"})


class Settings(BaseSettings):
    """强类型应用配置；实例化即完成缺失项与不安全默认值的校验。"""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FastAPI Admin"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: SecretStr
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800

    jwt_secret_key: SecretStr
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # 认证与会话安全
    login_max_failures: int = Field(default=5, ge=1, le=100)
    login_lock_minutes: int = Field(default=15, ge=1, le=1440)
    login_captcha_after_failures: int = Field(default=3, ge=0, le=100)
    login_captcha_expire_minutes: int = Field(default=5, ge=1, le=60)
    login_rate_limit_window_minutes: int = Field(default=5, ge=1, le=1440)
    login_rate_limit_max: int = Field(default=30, ge=1, le=10000)
    password_expire_days: int = Field(default=90, ge=0, le=3650)

    storage_backend: Literal["local"] = "local"
    upload_dir: Path = BASE_DIR / "uploads"
    upload_max_size_mb: int = Field(default=10, ge=1, le=1024)
    upload_allowed_extensions: list[str] = Field(
        default_factory=lambda: list(_DEFAULT_ALLOWED_EXTENSIONS)
    )
    upload_inline_extensions: list[str] = Field(
        default_factory=lambda: list(_DEFAULT_INLINE_EXTENSIONS)
    )

    # 导入导出：单次导入数据行数与单次导出行数上限，防止大表或超大文件拖垮进程
    import_max_rows: int = Field(default=1000, ge=1, le=100000)
    export_max_rows: int = Field(default=10000, ge=1, le=100000)

    # 异步任务（Celery + RabbitMQ）；本地无 RabbitMQ 时可开启 eager 内联执行
    celery_broker_url: SecretStr = SecretStr("amqp://guest:guest@127.0.0.1:5672//")
    celery_task_always_eager: bool = False
    celery_task_max_attempts: int = Field(default=3, ge=1, le=10)
    celery_task_time_limit: int = Field(default=300, ge=10, le=3600)
    celery_task_retry_base_seconds: int = Field(default=10, ge=0, le=600)

    # 邮件发送：console 只记录日志便于本地/测试，smtp 走真实邮件服务器
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""
    smtp_from_name: str = "FastAPI Admin"
    smtp_use_tls: bool = False
    smtp_start_tls: bool = True
    smtp_timeout: int = Field(default=15, ge=1, le=120)

    # Redis 缓存与分布式支撑；未配置或不可用时自动降级回退 MySQL/无缓存
    redis_url: SecretStr | None = None
    redis_key_prefix: str = "fastapi_admin:"
    redis_socket_timeout: float = Field(default=1.5, gt=0, le=30)
    redis_max_connections: int = Field(default=50, ge=1, le=1000)
    config_cache_ttl_seconds: int = Field(default=300, ge=0, le=86400)
    dict_cache_ttl_seconds: int = Field(default=300, ge=0, le=86400)
    auth_blacklist_negative_cache_seconds: int = Field(default=5, ge=0, le=3600)
    cache_double_delete_delay_seconds: float = Field(default=0.5, ge=0, le=10)

    # 运维配置敏感字段加密密钥（Fernet key）；未配置时拒绝保存敏感配置
    ops_secret_key: SecretStr | None = None

    cors_origins: list[str] = []
    log_level: str = "INFO"

    seed_admin_username: str = "admin"
    seed_admin_password: SecretStr | None = None

    @field_validator("upload_dir", mode="after")
    @classmethod
    def resolve_upload_dir(cls, value: Path) -> Path:
        """相对路径统一按 backend 根目录解析，避免受启动时工作目录影响。"""
        return value if value.is_absolute() else (BASE_DIR / value).resolve()

    @field_validator("upload_allowed_extensions", "upload_inline_extensions", mode="after")
    @classmethod
    def normalize_extensions(cls, value: list[str]) -> list[str]:
        """扩展名统一为小写、无前导点、去重并保持顺序。"""
        normalized = [item.strip().lower().lstrip(".") for item in value if item.strip()]
        return list(dict.fromkeys(normalized))

    @model_validator(mode="after")
    def validate_upload_settings(self) -> "Settings":
        """内联白名单必须是允许上传的子集，且不能包含可执行脚本的类型。"""
        allowed = set(self.upload_allowed_extensions)
        inline = set(self.upload_inline_extensions)
        if not inline.issubset(allowed):
            raise ValueError("UPLOAD_INLINE_EXTENSIONS 必须是 UPLOAD_ALLOWED_EXTENSIONS 的子集")
        if inline & _FORBIDDEN_INLINE_EXTENSIONS:
            raise ValueError("UPLOAD_INLINE_EXTENSIONS 不能包含可被浏览器执行的类型")
        return self

    @property
    def max_upload_bytes(self) -> int:
        """单个文件允许的最大字节数。"""
        return self.upload_max_size_mb * 1024 * 1024

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        """阻止空密钥、示例密钥以及明显不安全的部署组合进入运行状态。"""
        secret = self.jwt_secret_key.get_secret_value()
        if len(secret) < 32 or any(marker in secret.lower() for marker in _INSECURE_SECRET_MARKERS):
            raise ValueError("JWT_SECRET_KEY 必须是至少 32 位的随机字符串，且不能使用示例值")

        if not self.database_url.get_secret_value().strip():
            raise ValueError("DATABASE_URL 不能为空")

        if self.app_env == "production":
            if self.debug:
                raise ValueError("生产环境不允许开启 DEBUG")
            if "*" in self.cors_origins:
                raise ValueError("生产环境 CORS_ORIGINS 不能使用通配符 *")
            broker = self.celery_broker_url.get_secret_value()
            if "guest:guest@" in broker:
                raise ValueError("生产环境 CELERY_BROKER_URL 不能使用默认 guest 账号")

        if self.email_backend == "smtp" and (
            not self.smtp_host.strip() or not self.smtp_from.strip()
        ):
            raise ValueError("EMAIL_BACKEND=smtp 时必须配置 SMTP_HOST 与 SMTP_FROM")
        if self.smtp_use_tls and self.smtp_start_tls:
            raise ValueError("SMTP_USE_TLS 与 SMTP_START_TLS 不能同时开启")
        return self

    @property
    def database_url_value(self) -> str:
        """返回可供 SQLAlchemy 使用的明文连接串。"""
        return self.database_url.get_secret_value()

    @property
    def celery_broker_url_value(self) -> str:
        """返回供 Celery 使用的 broker 连接串。"""
        return self.celery_broker_url.get_secret_value()

    @property
    def smtp_password_value(self) -> str | None:
        """返回 SMTP 密码明文；未配置时为 None。"""
        if self.smtp_password is None:
            return None
        return self.smtp_password.get_secret_value()

    @property
    def redis_url_value(self) -> str | None:
        """返回 Redis 连接串；未配置或为空时返回 None（关闭 Redis 增强）。"""
        if self.redis_url is None:
            return None
        value = self.redis_url.get_secret_value().strip()
        return value or None

    @property
    def ops_secret_key_value(self) -> str | None:
        """返回运维配置加密密钥；未配置或为空时返回 None。"""
        if self.ops_secret_key is None:
            return None
        value = self.ops_secret_key.get_secret_value().strip()
        return value or None

    @property
    def test_database_url(self) -> str:
        """由当前库名派生独立的 `*_test` 库，避免测试误连开发数据。"""
        url = make_url(self.database_url_value)
        database = url.database or "fask_admin"
        test_database = database if database.endswith("_test") else f"{database}_test"
        return url.set(database=test_database).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    """进程内复用同一份配置；测试切换环境变量后需先调用 cache_clear()。"""
    return Settings()
