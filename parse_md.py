"""Turns Markdown into the shared document."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from itertools import groupby

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from document import Block, Code, Document, Heading, ListBlock, Paragraph, Quote, Rule, Run, Table

TAB_WIDTH = 4
# Deeper lists and quotes keep their text but stop moving to the right.
MAX_DEPTH = 10
SAFE_LINKS = ("http://", "https://", "mailto:")
MAX_LINK = 8000  # Typst refuses longer ones

# With html off, tags are not parsed. They stay in the text as they were typed.
_markdown = MarkdownIt("commonmark", {"html": False, "maxNesting": 100}).enable("table")


def parse_md(text: str, title: str) -> Document:
    return Document(title, _blocks(SyntaxTreeNode(_markdown.parse(text)).children))


def _blocks(nodes: Iterable[SyntaxTreeNode], depth: int = 0) -> list[Block]:
    blocks: list[Block] = []
    for node in nodes:
        if depth >= MAX_DEPTH and node.type in ("bullet_list", "ordered_list", "list_item", "blockquote"):
            blocks += _blocks(node.children, depth)
        else:
            blocks.append(_block(node, depth))
    return blocks


def _block(node: SyntaxTreeNode, depth: int) -> Block:
    match node.type:
        case "heading":
            return Heading(int(node.tag[1]), _inline(node))
        case "paragraph":
            return Paragraph(_inline(node))
        case "bullet_list" | "ordered_list":
            return ListBlock(
                items=[_blocks(item.children, depth + 1) for item in node.children],
                ordered=node.type == "ordered_list",
                start=int(node.attrs.get("start", 1)),
                # markdown-it hides the paragraphs of a tight list
                tight=all(
                    child.hidden
                    for item in node.children
                    for child in item.children
                    if child.type == "paragraph"
                ),
            )
        case "blockquote":
            return Quote(_blocks(node.children, depth + 1))
        case "fence" | "code_block":
            return Code(node.content.removesuffix("\n").expandtabs(TAB_WIDTH).split("\n"))
        case "table":
            return _table(node)
        case "hr":
            return Rule()
    raise ValueError(f"Unknown Markdown block: {node.type}")


def _table(node: SyntaxTreeNode) -> Table:
    head = node.children[0].children[0].children
    body = node.children[1].children if len(node.children) > 1 else []
    return Table(
        header=[_inline(cell) for cell in head],
        rows=[[_inline(cell) for cell in row.children] for row in body],
        align=[str(cell.attrs.get("style", "")).removeprefix("text-align:") or "left" for cell in head],
    )


def _inline(node: SyntaxTreeNode) -> list[Run]:
    """Read the inline content of a heading, paragraph or table cell."""
    runs: list[Run] = []
    for inline in node.children:
        for child in inline.children:
            _collect(child, Run(""), runs)
    return _join(runs)


def _collect(node: SyntaxTreeNode, style: Run, runs: list[Run]) -> None:
    match node.type:
        case "text":
            runs.append(replace(style, text=node.content))
        case "code_inline":
            runs.append(replace(style, text=node.content, code=True))
        case "softbreak":
            runs.append(replace(style, text=" "))
        case "hardbreak":
            runs.append(Run("\n"))
        case "image":
            # Images are never loaded, the reader sees the alt text.
            runs.append(replace(style, text=_plain(node) or "[image]"))
        case "strong":
            _collect_all(node, replace(style, bold=True), runs)
        case "em":
            _collect_all(node, replace(style, italic=True), runs)
        case "link":
            href = str(node.attrs.get("href", ""))
            works = href.lower().startswith(SAFE_LINKS) and len(href.encode()) <= MAX_LINK
            link = href if works else None
            _collect_all(node, replace(style, link=link), runs)
        case _:
            raise ValueError(f"Unknown Markdown text: {node.type}")


def _collect_all(node: SyntaxTreeNode, style: Run, runs: list[Run]) -> None:
    for child in node.children:
        _collect(child, style, runs)


def _join(runs: list[Run]) -> list[Run]:
    """Join neighbours that have the same style. Line breaks stay alone."""

    def style(run: Run) -> tuple:
        return run.text == "\n", run.bold, run.italic, run.code, run.link

    joined: list[Run] = []
    for (is_break, *look), group in groupby(runs, key=style):
        if is_break:
            joined += group
        elif text := "".join(run.text for run in group):
            joined.append(Run(text, *look))
    return joined


def _plain(node: SyntaxTreeNode) -> str:
    if node.type in ("text", "code_inline"):
        return node.content
    if node.type in ("softbreak", "hardbreak"):
        return " "
    return "".join(_plain(child) for child in node.children)
