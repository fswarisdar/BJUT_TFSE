"""WSGI entry point for the pilot behind a trusted HTTPS reverse proxy."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from .application import ApplicationService
from .web import WebApplication


def _https_origin(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise ValueError("ILL_PUBLIC_ORIGIN 必须是有效的 HTTPS 地址。") from error
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or any(character.isspace() for character in value)
    ):
        raise ValueError("ILL_PUBLIC_ORIGIN 必须是有效的 HTTPS 地址，且只能包含主机和端口。")
    host = parsed.hostname
    if ":" in host:
        host = f"[{host}]"
    if port not in {None, 443}:
        host = f"{host}:{port}"
    return "https://" + host


def create_app(db_path: str | Path | None = None, public_origin: str | None = None):
    """Build the WSGI callable. Waitress can load it with its `--call` option."""
    if db_path is None:
        db_path = os.environ.get("ILL_DB_PATH")
    if not db_path:
        raise ValueError("请设置 ILL_DB_PATH，指定试运行数据库文件。")
    origin = _https_origin(
        public_origin if public_origin is not None else os.environ.get("ILL_PUBLIC_ORIGIN", "")
    )
    router = WebApplication(ApplicationService(db_path), origin)

    def wsgi_app(environ, start_response):
        headers = {
            "Host": environ.get("HTTP_HOST", ""),
            "Cookie": environ.get("HTTP_COOKIE", ""),
            "Origin": environ.get("HTTP_ORIGIN", ""),
            "X-ILL-Request": environ.get("HTTP_X_ILL_REQUEST", ""),
            "Content-Type": environ.get("CONTENT_TYPE", ""),
            "Content-Length": environ.get("CONTENT_LENGTH") or "0",
        }
        response = router.respond(
            environ["REQUEST_METHOD"],
            environ.get("PATH_INFO", ""),
            environ.get("QUERY_STRING", ""),
            headers,
            environ["wsgi.input"],
            secure=environ["wsgi.url_scheme"] == "https",
        )
        start_response(f"{response.status.value} {response.status.phrase}", response.headers)
        return [response.body]

    return wsgi_app
