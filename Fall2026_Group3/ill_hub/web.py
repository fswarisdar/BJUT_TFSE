"""Shared web routes and the local HTTP entry point."""

import argparse
import json
import logging
import re
import sqlite3
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import BinaryIO
from urllib.parse import parse_qs, urlsplit

from .application import ApplicationService
from .circulation import CirculationService
from .errors import AuthenticationError, Conflict, NotFound, PermissionDenied, ValidationError
from .models import Role, Session

_ASSET_DIR = Path(__file__).with_name("web_assets")
_ASSETS = {
    "/": ("index.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
_COOKIE = "ill_hub_session"
_SESSION_DURATION = 8 * 60 * 60
_REQUEST_ROUTE = re.compile(r"/api/requests/([0-9]+)(/review)?")
_CIRCULATION_ROUTE = re.compile(r"/api/requests/([0-9]+)/(circulation|operations)")
_NOTIFICATION_ROUTE = re.compile(r"/api/notifications/([0-9]+)/read")
_TITLE_PUBLISHER_ROUTE = re.compile(r"/api/titles/([0-9]+)/publisher")
_ERROR_STATUS = {
    AuthenticationError: HTTPStatus.UNAUTHORIZED,
    PermissionDenied: HTTPStatus.FORBIDDEN,
    NotFound: HTTPStatus.NOT_FOUND,
    ValidationError: HTTPStatus.BAD_REQUEST,
    Conflict: HTTPStatus.CONFLICT,
}
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class WebResponse:
    status: HTTPStatus
    headers: list[tuple[str, str]]
    body: bytes


class WebError(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def _number(value: str | None) -> int:
    try:
        return int(value) if value is not None else 0
    except ValueError as exc:
        raise ValidationError("请填写有效的编号。") from exc


def _user(session: Session | None) -> dict | None:
    if session is None:
        return None
    user = {"id": session.user_id, "username": session.username, "role": session.role}
    if session.library_id is not None:
        user["library_id"] = session.library_id
    return user


class WebApplication:
    def __init__(self, application: ApplicationService, public_origin: str | None = None):
        self.application = application
        self.circulation = CirculationService(application)
        self.public_origin = public_origin
        self.public_host = urlsplit(public_origin).netloc.lower() if public_origin else None

    def respond(
        self,
        method: str,
        path: str,
        query: str,
        headers: Mapping[str, str],
        body: BinaryIO,
        *,
        secure: bool = False,
    ) -> WebResponse:
        try:
            self._check_host(headers.get("Host", ""))
            if self.public_origin and not secure:
                raise WebError(HTTPStatus.FORBIDDEN, "请通过 HTTPS 访问系统。")
            if method not in {"GET", "POST"}:
                raise WebError(HTTPStatus.METHOD_NOT_ALLOWED, "该请求方法不可用。")
            if method == "GET" and path in _ASSETS:
                filename, content_type = _ASSETS[path]
                return self._response(
                    HTTPStatus.OK, (_ASSET_DIR / filename).read_bytes(), content_type
                )
            if not path.startswith("/api/"):
                raise NotFound("未找到该页面。")
            session = self._session(headers.get("Cookie", ""))
            if method == "GET":
                try:
                    params = {
                        key: values[-1]
                        for key, values in parse_qs(query, max_num_fields=20).items()
                    }
                except ValueError as error:
                    raise ValidationError("查询条件过多。") from error
                return self._get_api(path, params, session)
            return self._post_api(path, self._read_json(path, headers, body), session)
        except WebError as error:
            return self._json(error.status, {"error": str(error)})
        except (
            AuthenticationError,
            PermissionDenied,
            NotFound,
            ValidationError,
            Conflict,
        ) as error:
            return self._json(_ERROR_STATUS[type(error)], {"error": str(error)})
        except UnicodeError:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "请求包含无效的文本字符。"})
        except (sqlite3.Error, OSError):
            _LOG.exception("处理网页请求失败")
            return self._json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "系统暂时无法处理请求，请重试。"}
            )

    def _check_host(self, host: str) -> None:
        if self.public_host:
            if host.lower() != self.public_host:
                raise WebError(HTTPStatus.FORBIDDEN, "请使用系统配置的访问地址。")
        elif re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::[0-9]+)?", host.lower()) is None:
            raise WebError(HTTPStatus.FORBIDDEN, "请使用本机地址访问项目。")

    def _session(self, cookie_header: str) -> Session | None:
        try:
            cookie = SimpleCookie(cookie_header).get(_COOKIE)
        except CookieError:
            return None
        return self.application.get_session(cookie.value) if cookie else None

    def _read_json(self, path: str, headers: Mapping[str, str], body: BinaryIO) -> dict:
        if headers.get("X-ILL-Request") != "1":
            raise WebError(HTTPStatus.FORBIDDEN, "请从项目网页提交操作。")
        origin = headers.get("Origin")
        if self.public_origin:
            valid_origin = origin == self.public_origin
        else:
            valid_origin = not origin or origin == "http://" + headers.get("Host", "")
        if not valid_origin:
            raise WebError(HTTPStatus.FORBIDDEN, "请从系统网页提交操作。")
        if headers.get("Content-Type", "").partition(";")[0].strip().lower() != "application/json":
            raise WebError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "请求需要使用 JSON 格式。")
        length = _number(headers.get("Content-Length"))
        limit = 262_144 if path == "/api/catalog/import" else 16_384
        if length > limit:
            raise WebError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "提交内容过长。")
        if length < 1:
            raise ValidationError("请求内容不能为空。")
        try:
            data = json.loads(body.read(length))
        except (ValueError, RecursionError) as exc:
            raise ValidationError("请求内容不是有效的 JSON。") from exc
        if not isinstance(data, dict):
            raise ValidationError("请求内容必须是 JSON 对象。")
        return data

    def _get_api(self, path: str, params: dict[str, str], session: Session | None) -> WebResponse:
        app = self.application
        if path == "/api/session":
            return self._json(HTTPStatus.OK, {"user": _user(session)})
        if session is None:
            raise AuthenticationError("请先登录。")
        match = _REQUEST_ROUTE.fullmatch(path)
        operation = _CIRCULATION_ROUTE.fullmatch(path)
        if path == "/api/reference":
            payload = {
                "libraries": [asdict(library) for library in app.list_libraries(session)],
                "titles": [asdict(title) for title in app.list_titles(session)],
            }
        elif path == "/api/catalog":
            query = params.get("q", "").strip()
            hits = app.search_catalog(session, query) if query else app.list_catalog(session)
            payload = {"hits": [asdict(hit) for hit in hits]}
        elif path == "/api/requests":
            requests = app.list_requests(session, status=params.get("status"))
            payload = {"requests": [asdict(request) for request in requests]}
        elif match and not match[2]:
            payload = asdict(app.get_request_progress(session, _number(match[1])))
        elif operation and operation[2] == "circulation":
            payload = self.circulation.details(session, _number(operation[1]))
        elif path == "/api/workbench":
            payload = self.circulation.workbench(session)
        elif path == "/api/audit":
            payload = {"entries": self.circulation.audit(session)}
        elif path == "/api/notifications":
            payload = {"notifications": self.circulation.list_notifications(session)}
        elif path == "/api/waitlist":
            if session.role == Role.READER:
                entries = app.list_reader_waitlist(session)
            else:
                entries = app.list_waitlist(
                    session,
                    _number(params.get("title_id")),
                    _number(params.get("lender_library_id")),
                )
            payload = {"entries": [asdict(entry) for entry in entries]}
        else:
            raise NotFound("未找到该页面。")
        return self._json(HTTPStatus.OK, payload)

    def _post_api(self, path: str, data: dict, session: Session | None) -> WebResponse:
        app = self.application
        if path == "/api/login":
            new_session = app.login(data.get("username"), data.get("password"))
            if session is not None:
                try:
                    app.logout(session)
                except AuthenticationError:
                    pass
            return self._json(HTTPStatus.OK, {"user": _user(new_session)}, cookie=new_session.token)
        if session is None:
            raise AuthenticationError("请先登录。")
        if path == "/api/logout":
            app.logout(session)
            return self._json(HTTPStatus.OK, {"user": None}, cookie="")
        match = _REQUEST_ROUTE.fullmatch(path)
        if match and match[2]:
            updated = app.review_request(
                session,
                _number(match[1]),
                approve=data.get("approve"),
                reason=data.get("reason", ""),
            )
            return self._json(HTTPStatus.OK, {"request": asdict(updated)})
        publisher_route = _TITLE_PUBLISHER_ROUTE.fullmatch(path)
        if publisher_route:
            title = app.set_title_publisher(
                session, _number(publisher_route[1]), data.get("publisher")
            )
            return self._json(HTTPStatus.OK, {"title": asdict(title)})
        operation = _CIRCULATION_ROUTE.fullmatch(path)
        if operation and operation[2] == "operations":
            payload = self.circulation.perform(
                session, _number(operation[1]), data.get("action"), data
            )
            return self._json(HTTPStatus.OK, payload)
        notification = _NOTIFICATION_ROUTE.fullmatch(path)
        if notification:
            value = self.circulation.mark_notification_read(session, _number(notification[1]))
            return self._json(HTTPStatus.OK, {"notification": value})
        if path == "/api/reminders":
            created = self.circulation.refresh_reminders(session)
            return self._json(HTTPStatus.OK, {"created": created})
        if path == "/api/catalog/import":
            payload = app.import_catalog(session, data.get("library_id"), data.get("csv"))
            return self._json(HTTPStatus.CREATED, payload)
        if path == "/api/requests":
            key = "request"
            value = app.submit_request(
                session,
                data.get("title_id"),
                data.get("lender_library_id"),
                data.get("pickup_library_id"),
            )
        elif path == "/api/waitlist":
            key = "entry"
            value = app.join_waitlist(session, data.get("title_id"), data.get("lender_library_id"))
        elif path == "/api/readers":
            key = "user"
            value = app.register_reader(session, data.get("username"), data.get("password"))
        elif path == "/api/librarians":
            key = "user"
            value = app.register_librarian(
                session,
                data.get("username"),
                data.get("password"),
                library_id=data.get("library_id"),
            )
        elif path == "/api/libraries":
            key = "library"
            value = app.register_library(session, data.get("name"))
        elif path == "/api/titles":
            key = "title"
            value = app.register_title(
                session,
                data.get("title"),
                data.get("author"),
                data.get("publisher", ""),
                isbn=data.get("isbn", ""),
                publication_year=data.get("publication_year"),
                edition=data.get("edition", ""),
            )
        elif path == "/api/copies":
            key = "copy"
            value = app.register_copy(
                session,
                data.get("title_id"),
                data.get("owner_library_id"),
                current_library_id=data.get("current_library_id"),
                available=data.get("available", True),
                barcode=data.get("barcode", ""),
            )
        else:
            raise NotFound("未找到该页面。")
        return self._json(HTTPStatus.CREATED, {key: asdict(value)})

    def _json(self, status: HTTPStatus, payload: dict, *, cookie: str | None = None) -> WebResponse:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return self._response(status, data, "application/json", cookie=cookie)

    def _response(
        self, status: HTTPStatus, data: bytes, content_type: str, *, cookie: str | None = None
    ) -> WebResponse:
        headers = [
            ("Content-Type", f"{content_type}; charset=utf-8"),
            ("Content-Length", str(len(data))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            (
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            ),
        ]
        if self.public_origin:
            headers.append(("Strict-Transport-Security", "max-age=31536000"))
        if cookie is not None:
            max_age = _SESSION_DURATION if cookie else 0
            cookie_header = (
                f"{_COOKIE}={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
            )
            if self.public_origin:
                cookie_header += "; Secure"
            headers.append(("Set-Cookie", cookie_header))
        return WebResponse(status, headers, data)


class ApplicationServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], application: ApplicationService, *, bind: bool):
        self.application = application
        self.router = WebApplication(application)
        super().__init__(address, WebHandler, bind_and_activate=bind)


class WebHandler(BaseHTTPRequestHandler):
    server: ApplicationServer

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        path, _, query = self.path.partition("?")
        response = self.server.router.respond(method, path, query, self.headers, self.rfile)
        try:
            self.send_response(response.status)
            for name, value in response.headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(response.body)
        except (BrokenPipeError, ConnectionResetError):
            return


def create_server(
    db_path: str | Path, port: int = 8000, *, bind_and_activate: bool = True
) -> ApplicationServer:
    application = ApplicationService(db_path)
    return ApplicationServer(("127.0.0.1", port), application, bind=bind_and_activate)


def main() -> int:
    parser = argparse.ArgumentParser(description="启动馆际互借网页")
    parser.add_argument(
        "--db", type=Path, default=Path("ill_hub.sqlite3"), help="SQLite 数据库文件"
    )
    parser.add_argument("--port", type=int, default=8000, help="本机网页端口")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 至 65535 之间。")
    try:
        with create_server(args.db, args.port) as server:
            print(f"馆际互借网页已启动 http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, sqlite3.Error, ValidationError) as error:
        parser.exit(1, f"启动失败。{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
