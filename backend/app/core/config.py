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
        return self

    @property
    def database_url_value(self) -> str:
        """返回可供 SQLAlchemy 使用的明文连接串。"""
        return self.database_url.get_secret_value()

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
