"""Reads an uploaded file: checks it, finds its encoding and decodes it."""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

MAX_BYTES = 10 * 1024 * 1024
KINDS = {".txt": "txt", ".md": "md"}
ENCODINGS = ("utf-8", "utf-16", "windows-1254", "windows-1252")

# Control characters have no shape on paper. Tab and newline stay.
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")
_LINE_END = re.compile(r"\r\n|[\r\x0b\x0c]")


class ReadError(ValueError):
    """A problem the user can fix. The message is shown as it is."""


@dataclass(slots=True)
class Source:
    name: str
    stem: str
    kind: str
    text: str
    encoding: str
    certain: bool


def check_size(size: int) -> None:
    if size > MAX_BYTES:
        raise ReadError("This file is over 10 MB. Split it into smaller files and try again.")


def read(name: str, data: bytes, encoding: str | None = None) -> Source:
    """Decode a file. Pass an encoding to use the user's choice, not the guess."""
    name = PurePosixPath(name.replace("\\", "/")).name
    path = PurePosixPath(name)
    kind = KINDS.get(path.suffix.lower())
    if kind is None:
        raise ReadError("Only .txt and .md files work here. Save your file as one of these and try again.")
    check_size(len(data))

    if encoding is None:
        text, encoding, certain = _detect(data)
    elif encoding in ENCODINGS:
        text, certain = _decode_as(data, encoding), False
    else:
        raise ReadError("This encoding is not supported. Pick one from the list.")

    text = _LINE_END.sub("\n", text.removeprefix("\ufeff"))
    text = _CONTROL.sub("", text)
    if not text.strip():
        raise ReadError("This file is empty. Add some text and try again.")
    return Source(name, path.stem, kind, text, encoding, certain)


def _detect(data: bytes) -> tuple[str, str, bool]:
    """Return the text, the encoding name and whether we are sure about it."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "replace"), "utf-16", True

    if b"\0" in data:
        guess = _utf16_without_bom(data)
        if guess is None:
            raise ReadError("This does not look like a text file. Choose a .txt or .md file with text in it.")
        return data.decode(guess, "replace"), "utf-16", False

    try:
        return data.decode("utf-8"), "utf-8", True
    except UnicodeDecodeError:
        pass

    # 1254 and 1252 differ in six letters: ĞğİıŞş are ÐðÝýÞþ in 1252. Those are
    # Icelandic, so 1254 is the better guess. Only 1252 has Ž and ž.
    for name in ("windows-1254", "windows-1252"):
        try:
            return data.decode(name), name, False
        except UnicodeDecodeError:
            continue
    return data.decode("windows-1254", "replace"), "windows-1254", False


def _utf16_without_bom(data: bytes) -> str | None:
    """Latin text in UTF-16 has a zero in nearly every second byte."""
    sample = data[:4096]
    half = len(sample) // 2
    even, odd = sample[0::2].count(0), sample[1::2].count(0)
    if odd > half * 0.6 and even < half * 0.1:
        return "utf-16-le"
    if even > half * 0.6 and odd < half * 0.1:
        return "utf-16-be"
    return None


def _decode_as(data: bytes, encoding: str) -> str:
    if encoding == "utf-16" and not data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = _utf16_without_bom(data) or "utf-16-le"
    return data.decode(encoding, "replace")
