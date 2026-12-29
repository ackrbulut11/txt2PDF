"""Turns the shared document into a PDF and into preview pages with Typst.

The user's text never becomes Typst code. The template below is fixed, and the
document reaches it as JSON data, so "#", "$" or "\\" are only letters.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import typst
from pydantic import Field

from document import (
    Block, Code, Document, Heading, ListBlock, Paragraph, PlainLines, Quote, Rule, Run, Table,
)

FONTS = Path(__file__).parent / "fonts"
PREVIEW_PAGES = 200

# Words this long may be wider than the page, so the template measures them.
_LONG_WORD = re.compile(r"(\S{24,})")

_FAMILIES = {
    # The other two families fill in letters that the first one does not have.
    "serif": ["Noto Serif", "Noto Sans", "JetBrains Mono"],
    "sans": ["Noto Sans", "Noto Serif", "JetBrains Mono"],
    "mono": ["JetBrains Mono", "Noto Sans", "Noto Serif"],
}
_MARGINS_MM = {"narrow": 15, "normal": 25, "wide": 35}


@dataclass(frozen=True, slots=True)
class Settings:
    font: Literal["serif", "sans", "mono"] = "serif"
    size: Annotated[int, Field(ge=8, le=18)] = 11
    bold: bool = False
    italic: bool = False
    margin: Literal["narrow", "normal", "wide"] = "normal"
    page_numbers: bool = True


class Superseded(Exception):
    """A newer request made this one useless while it waited."""


_TEMPLATE = r"""
#let doc = json(bytes(sys.inputs.doc))
#let look = json(bytes(sys.inputs.look))
#let gray = luma(238)
#let line-gray = luma(170)

#set document(title: doc.title)
#set page(
  paper: "a4",
  margin: look.margin * 1mm,
  numbering: if look.page_numbers { "1" },
)
#set text(
  font: look.fonts,
  size: look.size * 1pt,
  weight: if look.bold { "bold" } else { "regular" },
  style: if look.italic { "italic" } else { "normal" },
  hyphenate: false,
  // Turkish needs f and i apart, and code needs != to stay two signs.
  ligatures: false,
  features: (calt: 0),
)
#set par(leading: 0.65em, spacing: 1.1em, justify: false)
#set list(indent: 0.4em, body-indent: 0.6em, marker: ([•], [◦], [‣]))
#set enum(indent: 0.4em, body-indent: 0.5em)
#set table(stroke: 0.5pt + line-gray, inset: 0.5em)
#show heading: set text(weight: "bold")
#show heading: set block(above: 1.5em, below: 0.9em, sticky: true)
#show heading: it => {
  let scale = (2, 1.4, 1.2, 1.1, 1, 1).at(it.level - 1)
  set text(size: scale * look.size * 1pt)
  it
}

// A word that is wider than its place may break between any two letters.
#let long-word(word, width) = context {
  if measure(word).width <= width.to-absolute() { word } else { word.clusters().map(box).join() }
}

#let pieces(parts, width) = {
  for part in parts {
    if type(part) == str { text(part) } else { long-word(part.at(0), width) }
  }
}

#let runs(items, width) = {
  for item in items {
    if item == 0 { linebreak() } else {
      let (parts, bold, italic, code, url) = item
      let body = pieces(parts, width)
      if bold { body = text(weight: "bold", body) }
      if italic { body = text(style: "italic", body) }
      if code { body = highlight(fill: gray, extent: 0.1em, text(font: look.mono, size: 0.9em, body)) }
      if url != none { body = link(url, underline(body)) }
      body
    }
  }
}

// One block for each line is much faster than one paragraph with line breaks.
#let lines(items, width) = {
  set block(spacing: 0.65em)
  for item in items {
    if item == "" { block(text(" ")) }
    else if type(item) == str { block(text(item)) }
    else { block(pieces(item, width)) }
  }
}

#let blocks(items, width) = {
  for item in items {
    let kind = item.at(0)
    if kind == "p" { par(runs(item.at(1), width)) }
    else if kind == "h" { heading(level: item.at(1), runs(item.at(2), width)) }
    else if kind == "lines" { lines(item.at(1), width) }
    else if kind == "list" {
      let (_, ordered, start, tight, entries) = item
      let bodies = entries.map(entry => blocks(entry, width - 2em))
      if ordered { enum(start: start, tight: tight, ..bodies) } else { list(tight: tight, ..bodies) }
    }
    else if kind == "item" { runs(item.at(1), width) }
    else if kind == "quote" {
      block(
        stroke: (left: 2pt + line-gray),
        inset: (left: 1em, y: 0.2em),
        blocks(item.at(1), width - 1em),
      )
    }
    else if kind == "code" {
      block(width: 100%, fill: gray, inset: 0.9em, {
        set text(font: look.mono, size: 0.9em)
        lines(item.at(1), width - 2em)
      })
    }
    else if kind == "table" {
      let (_, header, rows, align) = item
      let room = width / align.len() - 1em
      table(
        columns: align.len(),
        align: (column, _) => (left: left, center: center, right: right).at(align.at(column)),
        table.header(..header.map(cell => text(weight: "bold", runs(cell.runs, room)))),
        ..rows.map(cell => runs(cell.runs, room)),
      )
    }
    else if kind == "rule" { block(above: 1.4em, below: 1.4em, line(length: 100%, stroke: 0.7pt + line-gray)) }
  }
}

#blocks(doc.blocks, 210mm - 2 * look.margin * 1mm)
"""


class Renderer:
    """One Typst compiler for the whole app. Fonts are read once, at the start."""

    def __init__(self) -> None:
        fonts = typst.Fonts(
            include_system_fonts=False,
            include_embedded_fonts=False,
            font_paths=[FONTS / name for name in ("noto-serif", "noto-sans", "jetbrains-mono")],
        )
        self._compiler = typst.Compiler(font_paths=fonts)
        # The compiler fails with "Already borrowed" when two threads use it.
        self._lock = threading.Lock()
        self.pdf(Document("", [Paragraph([Run("warm up", bold=True)])]), Settings())

    def pdf(self, document: Document, settings: Settings) -> bytes:
        return self._compile(document, settings, "pdf", None)

    def preview(
        self,
        document: Document,
        settings: Settings,
        still_wanted: Callable[[], bool] | None = None,
    ) -> tuple[list[bytes], bool]:
        """Return the pages as SVG, and whether the PDF has more pages than that."""
        blocks, was_cut = _first_blocks(document.blocks, PREVIEW_PAGES + 1)
        document = Document(document.title, blocks)
        pages = self._compile(document, settings, "svg", still_wanted)
        if isinstance(pages, bytes):
            pages = [pages]
        if was_cut and len(pages) <= PREVIEW_PAGES:
            pages.pop()  # the page where we cut may not be full
        more = was_cut or len(pages) > PREVIEW_PAGES
        return pages[:PREVIEW_PAGES], more

    def _compile(self, document, settings, format, still_wanted):
        inputs = {
            "doc": json.dumps(
                {"title": document.title, "blocks": _pack_blocks(document.blocks)}, ensure_ascii=False
            ),
            "look": json.dumps({
                "fonts": _FAMILIES[settings.font],
                "mono": _FAMILIES["mono"],
                "size": settings.size,
                "bold": settings.bold,
                "italic": settings.italic,
                "margin": _MARGINS_MM[settings.margin],
                "page_numbers": settings.page_numbers,
            }),
        }
        with self._lock:
            if still_wanted and not still_wanted():
                raise Superseded
            return self._compiler.compile(_TEMPLATE.encode(), format=format, sys_inputs=inputs)


def _pack_blocks(blocks: list[Block], tight: bool = False) -> list[list]:
    return [_pack_block(block, tight) for block in blocks]


def _pack_block(block: Block, tight: bool) -> list:
    match block:
        case Paragraph(runs):
            return ["item" if tight else "p", _pack_runs(runs)]
        case Heading(level, runs):
            return ["h", level, _pack_runs(runs)]
        case PlainLines(lines):
            return ["lines", _pack_lines(lines)]
        case Code(lines):
            return ["code", _pack_lines(lines)]
        case ListBlock(items, ordered, start, is_tight):
            return ["list", ordered, start, is_tight, [_pack_blocks(item, is_tight) for item in items]]
        case Quote(children):
            return ["quote", _pack_blocks(children)]
        case Table(header, rows, align):
            cells = [{"runs": _pack_runs(cell)} for row in rows for cell in row]
            return ["table", [{"runs": _pack_runs(cell)} for cell in header], cells, align]
        case Rule():
            return ["rule"]


def _pack_lines(lines: list[str]) -> list:
    return [_pack_text(line) if _LONG_WORD.search(line) else line for line in lines]


def _pack_runs(runs: list[Run]) -> list:
    return [
        0 if run.text == "\n" else [_pack_text(run.text), run.bold, run.italic, run.code, run.link]
        for run in runs
    ]


def _pack_text(text: str) -> list:
    """Split text so that each long word stands alone, as a list of one."""
    parts = _LONG_WORD.split(text)
    return [[part] if index % 2 else part for index, part in enumerate(parts) if part]


def _first_blocks(blocks: list[Block], pages: int) -> tuple[list[Block], bool]:
    """Return enough blocks to fill this many pages, and whether any were left out.

    What comes later in a document never changes an earlier page, so a preview of
    the beginning looks the same as the full PDF.
    """
    # At the smallest size and margin a page holds under 75 lines of 300 letters.
    room = pages * 75
    first: list[Block] = []
    for index, block in enumerate(blocks):
        match block:
            case PlainLines(lines) | Code(lines):
                for count, line in enumerate(lines):
                    room -= 1 + len(line) // 300
                    if room <= 0 and (count + 1 < len(lines) or index + 1 < len(blocks)):
                        return [*first, type(block)(lines[: count + 1])], True
            case Paragraph(runs) | Heading(_, runs):
                room -= 1 + sum(len(run.text) for run in runs) // 300
            case _:
                room -= 1
        first.append(block)
        if room <= 0 and index + 1 < len(blocks):
            return first, True
    return first, False
