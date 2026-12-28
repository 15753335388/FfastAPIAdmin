"""日志基础设施。

用 ContextVar 保存当前请求的 request_id，日志过滤器自动补齐该字段，
因此 service、repository 等深层代码无需逐层传递请求对象。
"""

import logging
from contextvars import ContextVar

REQUEST_ID_HEADER = "X-Request-ID"
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
# 当前请求的客户端信息，供 service 层写审计日志时读取，无需逐层传递 Request
client_ip_var: ContextVar[str] = ContextVar("client_ip", default="")
user_agent_var: ContextVar[str] = ContextVar("user_agent", default="")


class RequestIdFilter(logging.Filter):
    """为没有显式携带 request_id 的日志记录补充当前请求上下文。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        return True


def configure_logging(level: str = "INFO") -> None:
    """统一根日志与 uvicorn 日志的格式；非请求上下文中的 request_id 显示为 `-`。"""
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(RequestIdFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # 让 uvicorn 日志走统一格式
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
