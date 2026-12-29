"""The page must work without the internet and use only the agreed colours."""

import re
from pathlib import Path

WEB = Path(__file__).parent.parent / "src" / "web"
FILES = [path for path in WEB.iterdir() if path.suffix != ".ico"]
COLOURS = {"#ffffff", "#cfe0f5", "#e0403a", "#1f3fae", "#222222", "#f7d94c", "#8a9bc4"}


def test_nothing_comes_from_the_internet():
    for path in FILES:
        text = path.read_text("utf-8").replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"https?://|url\([\"']?//", text), path.name


def test_only_the_agreed_colours():
    for path in FILES:
        text = path.read_text("utf-8")
        found = {colour.lower() for colour in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", text)}
        assert found <= COLOURS, path.name
        assert not re.search(r"\b(rgba?|hsla?)\(|box-shadow|text-shadow|backdrop-filter", text), path.name
