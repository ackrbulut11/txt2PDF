"""Opens txt2PDF in its own window. This is the file that the desktop icon starts."""

from __future__ import annotations

import ctypes
import json
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).parent
TITLE = "txt2PDF"
HOST = "127.0.0.1"
PLACE_FILE = HERE.parent / ".venv" / "window.json"  # only the size and place of the window
MIN_SIZE = (760, 540)
MAX_SIZE = (1500, 1000)
WEBVIEW2_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2/"

# Squared paper to look at while the app is loading
LOADING = """<!DOCTYPE html><style>
html { height: 100%; background: #ffffff
  linear-gradient(#cfe0f5 1px, transparent 1px) 0 0 / 28px 28px; }
body { margin: 0; height: 100%; background:
  linear-gradient(90deg, #cfe0f5 1px, transparent 1px) 0 0 / 28px 28px; }
</style>"""


def tell(message: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x40)


def pick_size(screen_width: int, screen_height: int) -> tuple[int, int]:
    """Fill most of the screen, but leave the taskbar and some desktop visible."""
    return (
        max(MIN_SIZE[0], min(MAX_SIZE[0], int(screen_width * 0.86))),
        max(MIN_SIZE[1], min(MAX_SIZE[1], int(screen_height * 0.86))),
    )


def in_the_middle(screen, width: int, height: int) -> dict:
    width, height = min(width, screen.width), min(height, screen.height)
    left, top = (screen.width - width) // 2, (screen.height - height) // 3  # the taskbar is below
    return {"x": screen.x + left, "y": screen.y + top, "width": width, "height": height}


def read_place(screens: list, file: Path = PLACE_FILE) -> dict:
    """Where the window was last time, or a size that fits the main screen."""
    main = screens[0]
    fresh = in_the_middle(main, *pick_size(main.width, main.height))
    try:
        saved = json.loads(file.read_text("utf-8"))
        x, y, width, height = (int(saved[key]) for key in ("x", "y", "width", "height"))
        maximized = saved["maximized"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return fresh

    width, height = max(MIN_SIZE[0], width), max(MIN_SIZE[1], height)
    # The screen may be gone. Then the size stays, and the window opens in the middle.
    middle = x + width // 2
    for screen in screens:
        if screen.x <= middle <= screen.x + screen.width and screen.y - 10 <= y <= screen.y + screen.height - 60:
            return {"x": x, "y": y, "width": width, "height": height, "maximized": maximized}
    return in_the_middle(main, width, height) | {"maximized": maximized}


def save_place(window, file: Path = PLACE_FILE) -> None:
    form = window.native
    state = str(form.WindowState)
    bounds = form.Bounds if state == "Normal" else form.RestoreBounds
    scale = ctypes.windll.user32.GetDpiForWindow(form.Handle.ToInt32()) / 96
    place = {
        "x": round(bounds.X / scale),
        "y": round(bounds.Y / scale),
        "width": round(bounds.Width / scale),
        "height": round(bounds.Height / scale),
        "maximized": state == "Maximized",
    }
    try:
        file.write_text(json.dumps(place), "utf-8")
    except OSError:
        pass  # the folder may be read-only, the app works without this file


def show_open_window() -> bool:
    """When txt2PDF is already open, bring it to the front instead."""
    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.windll.user32
    kernel.CreateMutexW.restype = user.FindWindowW.restype = ctypes.c_void_p
    # The other copy may still be starting or closing, so give it some time.
    for _ in range(100):
        mutex = ctypes.c_void_p(kernel.CreateMutexW(None, False, "txt2PDF-window"))
        if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            return False  # Windows keeps the mutex until this process ends
        kernel.CloseHandle(mutex)
        window = ctypes.c_void_p(user.FindWindowW(None, TITLE))
        if window and user.IsWindowVisible(window):
            if user.IsIconic(window):
                user.ShowWindow(window, 9)  # SW_RESTORE
            user.SetForegroundWindow(window)
            return True
        time.sleep(0.1)
    return True


class LocalServer:
    """Runs app.py on a free port in this process, so closing the window ends both."""

    def start(self) -> str:
        import uvicorn

        from app import app

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind((HOST, 0))
        # Without a console there is nowhere to write a log
        self.server = uvicorn.Server(uvicorn.Config(app, log_config=None))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [listener]}, daemon=True)
        self.thread.start()
        while not self.server.started:
            if not self.thread.is_alive():
                raise RuntimeError("The local server did not start.")
            time.sleep(0.01)
        return f"http://{HOST}:{listener.getsockname()[1]}"


def main() -> None:
    if show_open_window():
        return

    # Windows shows our icon in the taskbar, not the one of Python
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("txt2PDF")
    import webview
    from webview.platforms import winforms

    if winforms.renderer != "edgechromium":
        tell("txt2PDF needs Microsoft Edge WebView2. Its download page opens now. Install it and start txt2PDF again.")
        webbrowser.open(WEBVIEW2_PAGE)
        return

    webview.settings["ALLOW_DOWNLOADS"] = True  # asks where to save the PDF
    place = read_place(webview.screens)
    window = webview.create_window(TITLE, html=LOADING, min_size=MIN_SIZE, **place)
    window.events.closing += lambda: save_place(window)

    def load() -> None:
        try:
            window.load_url(LocalServer().start())
        except Exception as error:
            tell(f"txt2PDF could not start.\n\n{error}")
            window.destroy()

    webview.start(load, icon=str(HERE / "web" / "icon.ico"))


if __name__ == "__main__":
    try:
        main()
    except ImportError:
        tell("txt2PDF is not set up yet. Double-click txt2PDF.cmd in its folder once.")
        sys.exit(1)
