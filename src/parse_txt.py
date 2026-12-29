"""Turns TXT into the shared document. Nothing in the text has a special meaning."""

from __future__ import annotations

from document import Document, PlainLines

TAB_WIDTH = 4


def parse_txt(text: str, title: str) -> Document:
    lines = text.expandtabs(TAB_WIDTH).split("\n")
    if lines and not lines[-1]:
        lines.pop()  # the newline that ends the last line is not a line itself
    return Document(title, [PlainLines(lines)])
