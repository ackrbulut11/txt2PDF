"""The local server: gives the page to the browser and answers its requests."""

from __future__ import annotations

import asyncio
import socket
import sys
import urllib.request
import uuid
import webbrowser
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http.client import HTTPException as HTTPProtocolError
from pathlib import Path
from typing import Literal
from urllib.parse import quote, unquote

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from document import Document
from parse_md import parse_md
from parse_txt import parse_txt
from reader import ReadError, check_size, read
from render import Renderer, Settings, Superseded

HERE = Path(__file__).parent
HOST = "127.0.0.1"
PORT = 8765
KEPT_FILES = 8
KEPT_PREVIEWS = 3

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@dataclass(slots=True)
class OpenFile:
    name: str
    data: bytes
    stem: str
    document: Document
    newest_preview: str = ""


class Recent(OrderedDict):
    """Keeps the last few things in memory and forgets older ones."""

    def __init__(self, limit: int) -> None:
        super().__init__()
        self.limit = limit

    def keep(self, key: str, value: object) -> None:
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.limit:
            self.popitem(last=False)

    def find(self, key: str, message: str):
        if key not in self:
            raise HTTPException(404, message)
        self.move_to_end(key)
        return self[key]


class EncodingChoice(BaseModel):
    encoding: Literal["utf-8", "utf-16", "windows-1254", "windows-1252"]


files = Recent(KEPT_FILES)
previews = Recent(KEPT_PREVIEWS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.renderer = Renderer()
    yield


# The built-in API pages load scripts from the internet, so they are off.
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
# Other websites must not reach this server through a name of their own.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])


@app.middleware("http")
async def add_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(HEADERS)
    # The user's text must not end up in the browser's cache on disk.
    is_private = request.url.path.startswith("/api/")
    response.headers["Cache-Control"] = "no-store" if is_private else "no-cache"
    return response


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status)


@app.exception_handler(ReadError)
async def on_read_error(_request: Request, error: ReadError):
    return _error(400, str(error))


@app.exception_handler(Superseded)
async def on_superseded(_request: Request, _error_: Superseded):
    return _error(409, "A newer request replaced this one.")


@app.exception_handler(HTTPException)
async def on_http_error(_request: Request, error: HTTPException):
    return _error(error.status_code, str(error.detail))


@app.exception_handler(RequestValidationError)
async def on_bad_request(_request: Request, _error_: RequestValidationError):
    return _error(422, "These settings are not valid. Reload the page and try again.")


@app.exception_handler(Exception)
async def on_crash(_request: Request, _error_: Exception):
    return _error(500, "This file could not be converted. Try again or choose another file.")


def _open(file_id: str, name: str, data: bytes, encoding: str | None = None) -> dict:
    source = read(name, data, encoding)
    parse = parse_md if source.kind == "md" else parse_txt
    files.keep(file_id, OpenFile(source.name, data, source.stem, parse(source.text, source.stem)))
    return {"id": file_id, "name": source.name, "encoding": source.encoding, "certain": source.certain}


def _file(file_id: str) -> OpenFile:
    return files.find(file_id, "This file is no longer open. Choose it again.")


@app.post("/api/files")
async def open_file(request: Request) -> dict:
    # The body is the file itself. A form upload could be written to disk.
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        check_size(len(data))
    name = unquote(request.headers.get("X-File-Name", ""))
    return await asyncio.to_thread(_open, uuid.uuid4().hex, name, bytes(data))


@app.post("/api/files/{file_id}/encoding")
async def change_encoding(file_id: str, choice: EncodingChoice) -> dict:
    file = _file(file_id)
    file.newest_preview = ""  # previews of the old text are not needed now
    return await asyncio.to_thread(_open, file_id, file.name, file.data, choice.encoding)


@app.post("/api/files/{file_id}/preview")
async def make_preview(file_id: str, settings: Settings, request: Request) -> dict:
    file = _file(file_id)
    preview_id = file.newest_preview = uuid.uuid4().hex
    pages, more = await asyncio.to_thread(
        request.app.state.renderer.preview,
        file.document,
        settings,
        still_wanted=lambda: file.newest_preview == preview_id,
    )
    previews.keep(preview_id, pages)
    return {"preview": preview_id, "pages": len(pages), "more": more}


@app.get("/api/previews/{preview_id}/{number}.svg")
async def preview_page(preview_id: str, number: int) -> Response:
    pages = previews.find(preview_id, "This preview is no longer open.")
    if not 1 <= number <= len(pages):
        raise HTTPException(404, "There is no such page.")
    return Response(pages[number - 1], media_type="image/svg+xml")


@app.post("/api/files/{file_id}/pdf")
async def make_pdf(file_id: str, settings: Settings, request: Request) -> Response:
    file = _file(file_id)
    pdf = await asyncio.to_thread(request.app.state.renderer.pdf, file.document, settings)
    name = quote(f"{file.stem}.pdf", safe="")
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"},
    )


app.mount("/fonts", StaticFiles(directory=HERE / "fonts"))
app.mount("/", StaticFiles(directory=HERE / "web", html=True))


def _listen() -> socket.socket:
    """Use the usual port, or any free one when it is taken."""
    for port in (PORT, 0):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((HOST, port))
            listener.listen()
            return listener
        except OSError:
            listener.close()
    raise SystemExit("No free port was found on this computer.")


def _is_running(url: str) -> bool:
    """True when txt2PDF already answers at this address."""
    try:
        with urllib.request.urlopen(url, timeout=1) as answer:
            return b"<title>TXT2PDF</title>" in answer.read(10_000)
    except (OSError, HTTPProtocolError):
        return False


def main() -> None:
    usual = f"http://{HOST}:{PORT}"
    if _is_running(usual):
        print(f"\n  txt2PDF is already running at {usual}\n", flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(usual)
        return

    listener = _listen()
    url = f"http://{HOST}:{listener.getsockname()[1]}"
    print(f"\n  txt2PDF is running at {url}\n  Close this window or press Ctrl+C to stop it.\n", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)  # the browser waits until the server answers
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[listener])


if __name__ == "__main__":
    main()
