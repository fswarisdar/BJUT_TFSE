import json
from http.client import HTTPResponse
from http.cookies import SimpleCookie
from io import BytesIO
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import pytest

from ill_hub import ApplicationService
from ill_hub.web import create_server
from ill_hub.wsgi import create_app


class MemorySocket:
    """Pass raw HTTP through the production handler in sandboxed test runs."""

    def __init__(self, incoming):
        self.incoming = incoming
        self.outgoing = bytearray()

    def makefile(self, mode, buffering=None):
        assert mode == "rb"
        return BytesIO(self.incoming)

    def sendall(self, data):
        self.outgoing.extend(data)


class WebClient:
    def __init__(self, server):
        self.server = server
        self.cookies = SimpleCookie()

    def request(self, method, path, *, data=None, mutation_header=True, host="127.0.0.1"):
        headers = [f"Host: {host}", "Connection: close"]
        if self.cookies:
            values = "; ".join(f"{name}={cookie.value}" for name, cookie in self.cookies.items())
            headers.append(f"Cookie: {values}")
        body = b""
        if data is not None:
            body = json.dumps(data).encode()
            headers.extend(["Content-Type: application/json", f"Content-Length: {len(body)}"])
            if mutation_header:
                headers.append("X-ILL-Request: 1")
        request = "\r\n".join([f"{method} {path} HTTP/1.1", *headers, "", ""]).encode()
        socket = MemorySocket(request + body)
        self.server.RequestHandlerClass(socket, ("127.0.0.1", 12345), self.server)

        response = HTTPResponse(MemorySocket(bytes(socket.outgoing)))
        response.begin()
        for value in response.headers.get_all("Set-Cookie", []):
            self.cookies.load(value)
        return response

    def get(self, path, status=200):
        response = self.request("GET", path)
        body = response.read()
        assert response.status == status, f"GET {path}: {body!r}"
        return json.loads(body)

    def post(self, path, data, status=200):
        response = self.request("POST", path, data=data)
        body = response.read()
        assert response.status == status, f"POST {path}: {body!r}"
        return json.loads(body)

    def login(self, username, password):
        return self.post("/api/login", {"username": username, "password": password})["user"]


@pytest.fixture
def site(tmp_path):
    db_path = tmp_path / "web.sqlite3"
    app = ApplicationService(db_path)
    app.create_initial_librarian("staff", "staff-pass")
    with create_server(db_path, port=0, bind_and_activate=False) as server:
        yield server


@pytest.fixture
def librarian(site):
    client = WebClient(site)
    assert client.login("staff", "staff-pass")["role"] == "librarian"
    return client


@pytest.fixture
def readers(site, librarian):
    clients = []
    for username in ("reader-one", "reader-two"):
        credentials = {"username": username, "password": "reader-pass"}
        librarian.post("/api/readers", credentials, 201)
        client = WebClient(site)
        user = client.login(**credentials)
        assert user["username"] == username
        assert user["role"] == "reader"
        clients.append(client)
    return clients


@pytest.fixture
def shelf(librarian):
    lender = librarian.post("/api/libraries", {"name": "合作馆"}, 201)["library"]
    pickup = librarian.post("/api/libraries", {"name": "取书馆"}, 201)["library"]
    title = librarian.post("/api/titles", {"title": "软件工程", "author": "Sommerville"}, 201)[
        "title"
    ]
    copies = []
    for library, available in ((lender, True), (pickup, False)):
        copy = librarian.post(
            "/api/copies",
            {"title_id": title["id"], "owner_library_id": library["id"], "available": available},
            201,
        )["copy"]
        copies.append(copy)
    return title, lender, pickup, copies


def test_web_assets_and_anonymous_session(site):
    client = WebClient(site)
    for route, content_type in (
        ("/", "text/html"),
        ("/styles.css", "text/css"),
        ("/app.js", "javascript"),
    ):
        response = client.request("GET", route)
        assert response.status == 200
        assert content_type in response.headers["Content-Type"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert response.read()
    assert client.get("/api/session") == {"user": None}
    assert "error" in client.get("/api/catalog", 401)
    assert "error" in client.get("/api/requests", 401)


def test_web_session_requires_credentials_and_valid_post_header(site):
    client = WebClient(site)
    credentials = {"username": "staff", "password": "staff-pass"}
    external_host = client.request("GET", "/api/session", host="example.com")
    assert external_host.status == 403
    response = client.request("POST", "/api/login", data=credentials, mutation_header=False)
    assert response.status == 403
    assert not client.cookies
    client.post("/api/login", {**credentials, "password": "wrong-pass"}, 401)

    user = client.login(**credentials)
    assert set(user) == {"id", "username", "role"}
    (cookie,) = client.cookies.values()
    assert cookie["httponly"]
    assert cookie["samesite"].lower() == "strict"
    assert client.get("/api/session") == {"user": user}
    assert client.request("GET", "/api/session").headers["Cache-Control"] == "no-store"
    assert client.request("POST", "/api/logout", data={}, mutation_header=False).status == 403
    assert client.get("/api/session") == {"user": user}

    other_client = WebClient(site)
    other_client.cookies.update(client.cookies)
    assert client.post("/api/logout", {}) == {"user": None}
    assert other_client.get("/api/session") == {"user": None}


def test_web_session_expires_server_side_even_when_cookie_is_replayed(site, monkeypatch):
    now = 1.0
    monkeypatch.setattr("ill_hub.application.monotonic", lambda: now)
    client = WebClient(site)
    user = client.login("staff", "staff-pass")
    (cookie,) = client.cookies.values()
    now += int(cookie["max-age"]) - 1
    assert client.get("/api/session") == {"user": user}
    now += 1
    assert client.get("/api/session") == {"user": None}
    client.get("/api/catalog", 401)


def test_web_catalog_search_and_approval_respect_roles_and_privacy(librarian, readers, shelf):
    reader, other_reader = readers
    title, lender, pickup, copies = shelf
    reader.post("/api/libraries", {"name": "读者无权登记的图书馆"}, 403)
    assert reader.get("/api/reference") == {"libraries": [lender, pickup], "titles": [title]}
    query = urlencode({"q": "软件"})
    results = reader.get(f"/api/catalog?{query}")["hits"]
    assert [result["copy"] for result in results] == copies
    assert [result["owner_library"] for result in results] == [lender, pickup]
    assert [result["current_library"] for result in results] == [lender, pickup]
    assert reader.get("/api/catalog?q=none")["hits"] == []

    application = {
        "title_id": title["id"],
        "lender_library_id": lender["id"],
        "pickup_library_id": pickup["id"],
    }
    request = reader.post("/api/requests", application, 201)["request"]
    assert request["status"] == "requested"
    path = f"/api/requests/{request['id']}"
    assert reader.get("/api/requests")["requests"] == [request]
    assert other_reader.get("/api/requests")["requests"] == []
    assert other_reader.get(path, 404) == other_reader.get(
        f"/api/requests/{request['id'] + 1}", 404
    )
    reader.post(f"{path}/review", {"approve": True}, 403)
    assert reader.get(path)["request"]["status"] == "requested"

    reviewed = librarian.post(f"{path}/review", {"approve": True, "reason": "确认可外借"})[
        "request"
    ]
    assert reviewed["id"] == request["id"]
    assert reviewed["status"] == "approved"
    assert librarian.get("/api/requests?status=requested")["requests"] == []
    assert librarian.get("/api/requests?status=approved")["requests"] == [reviewed]
    progress = reader.get(path)
    assert progress["request"] == reviewed
    assert [event["status"] for event in progress["events"]] == ["requested", "approved"]
    assert progress["events"][-1]["detail"] == "确认可外借"
    librarian.post(f"{path}/review", {"approve": False}, 409)


def test_web_waitlist_returns_only_the_readers_entries_and_staff_fifo(librarian, readers, shelf):
    first, second = readers
    title, lender, pickup, _ = shelf
    params = {"title_id": title["id"], "lender_library_id": pickup["id"]}
    first.post("/api/waitlist", {**params, "lender_library_id": lender["id"]}, 409)
    first_entry = first.post("/api/waitlist", params, 201)["entry"]
    first.post("/api/waitlist", params, 409)
    second_entry = second.post("/api/waitlist", params, 201)["entry"]
    path = f"/api/waitlist?{urlencode(params)}"
    assert first.get(path)["entries"] == [first_entry]
    assert second.get(path)["entries"] == [second_entry]
    assert librarian.get(path)["entries"] == [first_entry, second_entry]


def test_web_publisher_is_saved_and_visible_to_readers(librarian, readers, shelf):
    reader, _ = readers
    existing, _, _, copies = shelf
    assert existing["publisher"] == ""
    registered = librarian.post(
        "/api/titles",
        {"title": "人月神话", "author": "Brooks", "publisher": "清华大学出版社"},
        201,
    )["title"]
    assert registered["publisher"] == "清华大学出版社"

    publisher = {"publisher": "电子工业出版社"}
    path = f"/api/titles/{existing['id']}/publisher"
    reader.post(path, publisher, 403)
    librarian.post(path, {"publisher": " "}, 400)
    librarian.post(path, {"publisher": "出" * 161}, 400)
    librarian.post(f"/api/titles/{registered['id'] + 1}/publisher", publisher, 404)
    assert reader.get("/api/reference")["titles"] == [existing, registered]

    corrected = librarian.post(path, publisher)["title"]
    assert corrected == {**existing, **publisher}
    assert reader.get("/api/reference")["titles"] == [corrected, registered]
    hits = reader.get("/api/catalog?q=Sommerville")["hits"]
    assert [hit["copy"] for hit in hits] == copies
    assert [hit["title"] for hit in hits] == [corrected, corrected]
    assert reader.get(f"/api/catalog?{urlencode({'q': publisher['publisher']})}")["hits"] == []


def test_web_scoped_staff_can_import_copies_only_for_their_library(site, librarian, readers, shelf):
    reader, _ = readers
    _, lender, pickup, _ = shelf
    credentials = {"username": "partner", "password": "partner-password"}
    staff_form = {**credentials, "library_id": lender["id"]}
    reader.post("/api/librarians", staff_form, 403)
    account = librarian.post("/api/librarians", staff_form, 201)["user"]
    assert account["library_id"] == lender["id"]
    partner = WebClient(site)
    assert partner.login(**credentials) == account
    assert partner.get("/api/session")["user"] == account

    csv = (
        "title,author,publisher,publication_year,edition,isbn,barcode\n"
        "编译原理,测试作者,机械工业出版社,2015,第2版,9780132350884,PILOT-COPY-1\n"
    )
    path = "/api/catalog/import"
    partner.post(path, {"library_id": pickup["id"], "csv": csv}, 403)
    reader.post(path, {"library_id": lender["id"], "csv": csv}, 403)
    assert partner.post(path, {"library_id": lender["id"], "csv": csv}, 201) == {
        "titles_added": 1,
        "copies_added": 1,
    }
    [result] = reader.get("/api/catalog?" + urlencode({"q": "编译原理"}))["hits"]
    assert result["owner_library"] == lender
    assert result["title"]["publisher"] == "机械工业出版社"
    assert result["title"]["publication_year"] == 2015
    assert result["copy"]["barcode"] == "PILOT-COPY-1"


def test_web_routes_shipping_receipt_audit_and_private_notifications(
    site, librarian, readers, shelf
):
    reader, other_reader = readers
    title, lender, pickup, copies = shelf
    staff = []
    for username, library in (("partner", lender), ("pickup", pickup)):
        credentials = {"username": username, "password": "partner-password"}
        librarian.post("/api/librarians", {**credentials, "library_id": library["id"]}, 201)
        client = WebClient(site)
        client.login(**credentials)
        staff.append(client)
    partner_staff, pickup_staff = staff

    request = reader.post(
        "/api/requests",
        {
            "title_id": title["id"],
            "lender_library_id": lender["id"],
            "pickup_library_id": pickup["id"],
        },
        201,
    )["request"]
    path = f"/api/requests/{request['id']}"
    partner_staff.post(path + "/review", {"approve": True})
    details = partner_staff.get(path + "/circulation")
    assert "ship" in details["actions"]
    assert details["copies"] == [copies[0]]
    assert "ship" not in pickup_staff.get(path + "/circulation")["actions"]

    operation = path + "/operations"
    ship = {"action": "ship", "copy_id": copies[0]["id"], "tracking": "TRACK-1"}
    reader.post(operation, ship, 403)
    pickup_staff.post(operation, ship, 403)
    shipped = partner_staff.post(operation, ship)
    assert shipped["request"]["status"] == "in_transit"
    assert shipped["shipment"]["tracking"] == "TRACK-1"
    partner_staff.post(operation, ship, 409)
    pickup_staff.post(operation, {"action": "lend"}, 409)
    partner_staff.post(operation, {"action": "receive"}, 403)
    received = pickup_staff.post(operation, {"action": "receive", "library_id": pickup["id"]})
    assert received["request"]["status"] == "available_here"
    assert reader.get(path + "/circulation")["shipment"]["received_at"]
    assert pickup_staff.get("/api/workbench")["counts"]["available_here"] == 1
    assert {"ship", "receive"} <= {
        entry["action"] for entry in partner_staff.get("/api/audit")["entries"]
    }
    reader.get("/api/audit", 403)
    assert isinstance(pickup_staff.post("/api/reminders", {})["created"], int)

    notices = reader.get("/api/notifications")["notifications"]
    [arrival] = [notice for notice in notices if notice["kind"] == "arrived"]
    assert arrival["request_id"] == request["id"]
    assert arrival["read_at"] is None
    assert other_reader.get("/api/notifications")["notifications"] == []
    read = f"/api/notifications/{arrival['id']}/read"
    other_reader.post(read, {}, 404)
    seen = reader.post(read, {})["notification"]
    assert seen["read_at"]
    assert reader.post(read, {})["notification"] == seen


def test_wsgi_uses_configured_https_host_and_secure_session_cookie(tmp_path):
    db_path = tmp_path / "pilot.sqlite3"
    ApplicationService(db_path).create_initial_librarian("pilot", "pilot-password")
    with pytest.raises(ValueError, match="HTTPS"):
        create_app(db_path, "http://library.example.test")
    web = create_app(db_path, "https://library.example.test")

    def request(
        path, *, host="library.example.test", origin=None, data=None, cookie=None, scheme="https"
    ):
        environ = {}
        setup_testing_defaults(environ)
        environ["HTTP_HOST"] = host
        environ["wsgi.url_scheme"] = scheme
        environ["PATH_INFO"] = path
        if origin is not None:
            environ["HTTP_ORIGIN"] = origin
        if cookie is not None:
            environ["HTTP_COOKIE"] = cookie
        if data is not None:
            body = json.dumps(data).encode()
            environ.update(
                REQUEST_METHOD="POST",
                HTTP_X_ILL_REQUEST="1",
                CONTENT_TYPE="application/json",
                CONTENT_LENGTH=str(len(body)),
            )
            environ["wsgi.input"] = BytesIO(body)
        response = {}

        def start_response(status, headers):
            response.update(status=int(status.split()[0]), headers=dict(headers))

        body = b"".join(web(environ, start_response))
        return response["status"], response["headers"], json.loads(body)

    assert request("/api/session", host="other.example.test")[0] == 403
    credentials = {"username": "pilot", "password": "pilot-password"}
    assert (
        request(
            "/api/login", data=credentials, origin="https://library.example.test", scheme="http"
        )[0]
        == 403
    )
    assert request("/api/login", data=credentials)[0] == 403
    assert request("/api/login", data=credentials, origin="https://other.example.test")[0] == 403
    status, headers, payload = request(
        "/api/login", data=credentials, origin="https://library.example.test"
    )
    assert status == 200
    assert payload["user"]["role"] == "librarian"
    assert "Strict-Transport-Security" in headers
    cookies = SimpleCookie(headers["Set-Cookie"])
    (session_cookie,) = cookies.values()
    assert session_cookie["secure"]
    assert session_cookie["httponly"]
    assert session_cookie["samesite"].lower() == "strict"
    assert int(session_cookie["max-age"]) > 0
    token_cookie = f"{session_cookie.key}={session_cookie.value}"
    assert request("/api/session", cookie=token_cookie)[2] == payload
    assert (
        request("/api/logout", data={}, cookie=token_cookie, origin="https://library.example.test")[
            0
        ]
        == 200
    )
    assert request("/api/session", cookie=token_cookie)[2] == {"user": None}
