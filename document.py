"""The shared document model. Parsers build it, render.py turns it into a PDF."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Run:
    """A piece of text with one style. A line break is a run with text "\\n"."""

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    link: str | None = None


@dataclass(slots=True)
class Heading:
    level: int
    runs: list[Run]


@dataclass(slots=True)
class Paragraph:
    runs: list[Run]


@dataclass(slots=True)
class ListBlock:
    items: list[list[Block]]
    ordered: bool = False
    start: int = 1
    tight: bool = True


@dataclass(slots=True)
class Quote:
    blocks: list[Block]


@dataclass(slots=True)
class Code:
    lines: list[str]


@dataclass(slots=True)
class Table:
    header: list[list[Run]]
    rows: list[list[list[Run]]]
    align: list[str]  # "left", "center" or "right" for each column


@dataclass(slots=True)
class Rule:
    """A horizontal line."""


@dataclass(slots=True)
class PlainLines:
    """Lines of a TXT file, kept exactly as they were written."""

    lines: list[str]


Block = Heading | Paragraph | ListBlock | Quote | Code | Table | Rule | PlainLines


@dataclass(slots=True)
class Document:
    title: str
    blocks: list[Block] = field(default_factory=list)
