import io
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import quote, unquote

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

import app as server

DEFAULTS = {
    "font": "serif", "size": 11, "bold": False, "italic": False, "margin": "normal", "page_numbers": True,
}


@pytest.fixture(scope="module")
def client():
    with TestClient(server.app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def upload(client):
    def send(name, data):
        return client.post("/api/files", content=data, headers={"X-File-Name": quote(name)})

    return send


def test_whole_way_from_file_to_pdf(client, upload):
    file = upload("Çığ notları.md", "# Başlık\n\nığüşöç **äöüß**".encode()).json()
    assert (file["name"], file["encoding"], file["certain"]) == ("Çığ notları.md", "utf-8", True)

    preview = client.post(f"/api/files/{file['id']}/preview", json=DEFAULTS).json()
    assert (preview["pages"], preview["more"]) == (1, False)
    page = client.get(f"/api/previews/{preview['preview']}/1.svg")
    assert page.headers["content-type"] == "image/svg+xml" and page.content.startswith(b"<svg")
    assert client.get(f"/api/previews/{preview['preview']}/2.svg").status_code == 404

    pdf = client.post(f"/api/files/{file['id']}/pdf", json=DEFAULTS)
    assert unquote(pdf.headers["content-disposition"]).endswith("''Çığ notları.pdf")
    assert "ığüşöç äöüß" in PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text()


def test_change_encoding(client, upload):
    file = upload("a.txt", "Það".encode("windows-1252")).json()
    assert (file["encoding"], file["certain"]) == ("windows-1254", False)
    changed = client.post(f"/api/files/{file['id']}/encoding", json={"encoding": "windows-1252"}).json()
    assert (changed["id"], changed["encoding"]) == (file["id"], "windows-1252")
    pdf = client.post(f"/api/files/{file['id']}/pdf", json=DEFAULTS).content
    assert "Það" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("a.docx", b"x", "Only .txt and .md"),
        ("a.txt", b"", "empty"),
        ("a.txt", b"x" * (10 * 1024 * 1024 + 1), "10 MB"),
    ],
)
def test_bad_files_get_a_clear_message(upload, name, data, message):
    answer = upload(name, data)
    assert answer.status_code == 400 and message in answer.json()["error"]


@pytest.mark.parametrize(
    "change", [{"size": 7}, {"size": 19}, {"font": "comic"}, {"margin": "none"}, {"bold": "maybe"}]
)
def test_bad_settings(client, upload, change):
    file = upload("a.txt", b"x").json()
    answer = client.post(f"/api/files/{file['id']}/preview", json=DEFAULTS | change)
    assert answer.status_code == 422 and "not valid" in answer.json()["error"]


def test_unknown_file(client):
    answer = client.post("/api/files/none/preview", json=DEFAULTS)
    assert answer.status_code == 404 and "Choose it again" in answer.json()["error"]


def test_old_files_are_forgotten(client, upload):
    first = upload("a.txt", b"x").json()["id"]
    for _ in range(server.KEPT_FILES):
        upload("b.txt", b"x")
    assert client.post(f"/api/files/{first}/pdf", json=DEFAULTS).status_code == 404


def test_page_answers_while_a_file_is_converted(client, upload):
    file = upload("a.txt", b"some words to fill a line\n" * 40_000).json()
    done = threading.Event()

    def convert():
        client.post(f"/api/files/{file['id']}/pdf", json=DEFAULTS)
        done.set()

    worker = threading.Thread(target=convert)
    worker.start()
    slowest, answers = 0.0, 0
    while not done.is_set():
        start = time.perf_counter()
        assert client.get("/api/previews/none/1.svg").status_code == 404
        slowest, answers = max(slowest, time.perf_counter() - start), answers + 1
    worker.join()
    assert answers > 5 and slowest < 1


def test_waiting_old_previews_are_dropped(client, upload):
    file = upload("a.txt", b"some words to fill a line\n" * 5_000).json()
    codes = []

    def convert(size):
        codes.append(client.post(f"/api/files/{file['id']}/preview", json=DEFAULTS | {"size": size}).status_code)

    workers = [threading.Thread(target=convert, args=(size,)) for size in range(8, 16)]
    for worker in workers:
        worker.start()
        time.sleep(0.02)
    for worker in workers:
        worker.join()
    assert codes.count(200) <= 3 and set(codes) == {200, 409}


def test_other_websites_cannot_use_the_server(client):
    assert client.get("/fonts/noto-sans/OFL.txt", headers={"Host": "evil.example"}).status_code == 400


def test_answers_are_not_stored_on_disk(client):
    answer = client.get("/api/previews/none/1.svg")
    assert answer.headers["cache-control"] == "no-store"
    assert "default-src 'self'" in answer.headers["content-security-policy"]


@pytest.mark.parametrize(("page", "ours"), [(b"<title>TXT2PDF</title>", True), (b"<title>Other</title>", False)])
def test_finds_an_app_that_is_already_running(page, ours):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as other:
        threading.Thread(target=other.handle_request, daemon=True).start()
        assert server._is_running(f"http://127.0.0.1:{other.server_port}") is ours
    assert not server._is_running(f"http://127.0.0.1:{other.server_port}")
