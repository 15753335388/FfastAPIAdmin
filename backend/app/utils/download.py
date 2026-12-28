"""下载响应头工具：生成兼容 ASCII 与非 ASCII 文件名的 Content-Disposition。"""

from urllib.parse import quote


def content_disposition(filename: str, disposition: str = "attachment") -> str:
    """生成 Content-Disposition 头；非 ASCII 文件名通过 RFC 5987 的 filename* 传递。"""
    fallback = filename.encode("ascii", "ignore").decode().replace('"', "").strip() or "file"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"
