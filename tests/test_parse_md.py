from document import Code, Heading, ListBlock, Paragraph, Quote, Rule, Run, Table
from parse_md import parse_md


def blocks(text):
    return parse_md(text, "t").blocks


def text_of(runs):
    return "".join(run.text for run in runs)


def test_headings_and_rule():
    assert blocks("# Üç dil\n\n---\n\n### Straße") == [
        Heading(1, [Run("Üç dil")]),
        Rule(),
        Heading(3, [Run("Straße")]),
    ]


def test_bold_italic_and_code():
    [paragraph] = blocks("a **b** *c* ***d*** `e*f*`")
    assert paragraph.runs == [
        Run("a "),
        Run("b", bold=True),
        Run(" "),
        Run("c", italic=True),
        Run(" "),
        Run("d", bold=True, italic=True),
        Run(" "),
        Run("e*f*", code=True),
    ]


def test_nested_lists():
    [outer] = blocks("- a\n  - b\n    1. c\n    2. d\n  - e\n- f")
    assert isinstance(outer, ListBlock) and outer.tight and len(outer.items) == 2
    middle = outer.items[0][1]
    assert [text_of(item[0].runs) for item in middle.items] == ["b", "e"]
    inner = middle.items[0][1]
    assert inner.ordered and [text_of(item[0].runs) for item in inner.items] == ["c", "d"]


def test_list_start_and_loose_list():
    [block] = blocks("5. a\n\n6. b")
    assert (block.ordered, block.start, block.tight) == (True, 5, False)


def test_quote_and_code():
    assert blocks("> a\n>\n> > b") == [Quote([Paragraph([Run("a")]), Quote([Paragraph([Run("b")])])])]
    assert blocks("```py\ndef f():\n\treturn 1\n\nx\n```") == [Code(["def f():", "    return 1", "", "x"])]
    assert blocks("    indented") == [Code(["indented"])]


def test_table():
    [table] = blocks("| a | b | c |\n|:--|:-:|--:|\n| 1 | **2** | 3 |")
    assert table == Table(
        header=[[Run("a")], [Run("b")], [Run("c")]],
        rows=[[[Run("1")], [Run("2", bold=True)], [Run("3")]]],
        align=["left", "center", "right"],
    )
    [empty] = blocks("| a |\n|---|")
    assert empty.rows == []


def test_html_stays_as_text():
    result = blocks('<script>alert("x")</script>\n\na <b>b</b> <!-- c -->')
    assert [text_of(b.runs) for b in result] == ['<script>alert("x")</script>', "a <b>b</b> <!-- c -->"]


def test_images_become_alt_text():
    [paragraph] = blocks("![a *red* cat](https://example.com/cat.png) ![](x.png)")
    assert text_of(paragraph.runs) == "a red cat [image]"


def test_links():
    [paragraph] = blocks("[**a** b](https://example.com) [c](file.md) <mailto:x@y.z>")
    assert paragraph.runs == [
        Run("a", bold=True, link="https://example.com"),
        Run(" b", link="https://example.com"),
        Run(" c "),
        Run("mailto:x@y.z", link="mailto:x@y.z"),
    ]
    assert text_of(blocks("[x](javascript:alert(1))")[0].runs) == "[x](javascript:alert(1))"


def test_line_breaks():
    [paragraph] = blocks("a\nb  \nc")
    assert paragraph.runs == [Run("a b"), Run("\n"), Run("c")]
