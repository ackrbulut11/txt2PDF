"""Turns the shared document into a PDF and into preview pages with Typst.

The user's text never becomes Typst code. The template below is fixed, and the
document reaches it as JSON data, so "#", "$" or "\\" are only letters.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Literal

import typst
from pydantic import Field

from document import (
    Block, Code, Document, Heading, ListBlock, Paragraph, PlainLines, Quote, Rule, Run, Table,
)

FONTS = Path(__file__).parent / "fonts"
PREVIEW_PAGES = 200

# Words this long may be wider than their place, so the template measures them.
_LONG_WORD = re.compile(r"(\S{10,})")
_LONG_WORD_IN_CELL = re.compile(r"(\S{4,})")  # table columns can be very narrow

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
  // Noto Serif builds signs like ≠ from two parts that do not meet.
  font: look.fonts.map(name => (name: name, covers: if name == "Noto Serif" { regex("[^\u{2200}-\u{22ff}]") } else { regex(".") })),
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

// A word that is wider than its place may break between letters. On a wide line
// it breaks after every few letters, which takes far less memory.
#let long-word(word, width) = context {
  let have = measure(word).width
  let room = width.to-absolute()
  if have <= room { word } else {
    let letters = word.clusters()
    let in-line = calc.max(room / have, 0) * letters.len()
    let step = calc.clamp(calc.floor(in-line / 12), 1, 8)
    letters.chunks(step).map(part => box(part.join())).join()
  }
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
  let previous = none
  for item in items {
    let kind = item.at(0)
    // Without this, a list sticks to the paragraph above it.
    if previous == "p" { parbreak() }
    previous = kind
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
        # At the smallest size and margin a page holds under 75 lines.
        blocks, room = _first_blocks(document.blocks, (PREVIEW_PAGES + 1) * 75)
        was_cut = room <= 0 and blocks != document.blocks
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
            return ["list", ordered, start, is_tight, [_pack_item(item, is_tight) for item in items]]
        case Quote(children):
            return ["quote", _pack_blocks(children)]
        case Table(header, rows, align):
            cells = [_pack_cell(cell) for row in rows for cell in row]
            return ["table", [_pack_cell(cell) for cell in header], cells, align]
        case Rule():
            return ["rule"]


def _pack_item(blocks: list[Block], tight: bool) -> list[list]:
    # Two paragraphs in one item need space between them, even in a tight list.
    paragraphs = sum(isinstance(block, Paragraph) for block in blocks)
    return _pack_blocks(blocks, tight and paragraphs <= 1)


def _pack_cell(runs: list[Run]) -> dict:
    return {"runs": _pack_runs(runs, _LONG_WORD_IN_CELL)}


def _pack_lines(lines: list[str]) -> list:
    return [
        _pack_text(line, _LONG_WORD) if _LONG_WORD.search(line) or "\u00a0" in line else line
        for line in lines
    ]


def _pack_runs(runs: list[Run], long_word: re.Pattern = _LONG_WORD) -> list:
    return [
        0 if run.text == "\n" else [_pack_text(run.text, long_word), run.bold, run.italic, run.code, run.link]
        for run in runs
    ]


def _pack_text(text: str, long_word: re.Pattern) -> list:
    """Split text so that each long word stands alone, as a list of one."""
    # A non-breaking space would push the rest of the line off the page.
    parts = long_word.split(text.replace("\u00a0", " "))
    return [[part] if index % 2 else part for index, part in enumerate(parts) if part]


def _first_blocks(blocks: list[Block], room: int) -> tuple[list[Block], int]:
    """Return blocks from the beginning that fill this many lines, and the room left.

    What comes later in a document does not change an earlier page, so a preview of
    the beginning looks the same as the full PDF. Tables and numbered lists are the
    exception: their last rows can change the width of the first ones. They stay whole.
    """
    first: list[Block] = []
    for block in blocks:
        if room <= 0:
            break
        match block:
            case PlainLines(lines) | Code(lines):
                kept = []
                for line in lines:
                    if room <= 0:
                        break
                    kept.append(line)
                    room -= _least_lines(len(line))
                block = type(block)(kept)
            case ListBlock(items, ordered=False):
                kept = []
                for item in items:
                    if room <= 0:
                        break
                    part, room = _first_blocks(item, room)
                    kept.append(part)
                block = replace(block, items=kept)
            case Paragraph(runs) | Heading(_, runs):
                room -= _least_lines(sum(len(run.text) for run in runs))
            case _:
                room -= 1
        first.append(block)
    return first, room


def _least_lines(letters: int) -> int:
    return 1 + letters // 300  # no line holds 300 letters
