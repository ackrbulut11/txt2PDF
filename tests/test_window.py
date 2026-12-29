import json
from types import SimpleNamespace

import httpx2
import pytest

from window import MAX_SIZE, MIN_SIZE, LocalServer, pick_size, read_place

MAIN = SimpleNamespace(x=0, y=0, width=1440, height=900)
SECOND = SimpleNamespace(x=-1920, y=0, width=1920, height=1080)


@pytest.mark.parametrize(
    ("screen", "size"),
    [((1440, 900), (1238, 774)), ((800, 600), MIN_SIZE), ((3840, 2160), MAX_SIZE)],
)
def test_window_fits_the_screen(screen, size):
    assert pick_size(*screen) == size


def test_window_opens_where_it_was(tmp_path):
    file = tmp_path / "window.json"
    place = {"x": -1500, "y": 40, "width": 760, "height": 540, "maximized": False}
    file.write_text(json.dumps(place))
    assert read_place([MAIN, SECOND], file) == place
    # Without the second screen only the size is kept
    assert read_place([MAIN], file) == {
        "x": 340, "y": 120, "width": 760, "height": 540, "maximized": False,
    }


@pytest.mark.parametrize("text", [None, "", "{}", "[1]", '{"x": "a", "y": 0, "width": 1, "height": 1}'])
def test_missing_or_broken_file_gives_the_first_size(tmp_path, text):
    file = tmp_path / "window.json"
    if text is not None:
        file.write_text(text)
    assert read_place([MAIN], file) == {"x": 101, "y": 42, "width": 1238, "height": 774}


def test_server_starts_on_a_free_port():
    server = LocalServer()
    address = server.start()
    assert "<title>TXT2PDF</title>" in httpx2.get(address).text
    server.server.should_exit = True
    server.thread.join(5)
    assert not server.thread.is_alive()
