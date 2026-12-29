from document import PlainLines
from parse_txt import parse_txt


def lines(text):
    [block] = parse_txt(text, "t").blocks
    assert isinstance(block, PlainLines)
    return block.lines


def test_keeps_lines_blank_lines_and_indents():
    assert lines("a\n\n\n  b\n      c\n") == ["a", "", "", "  b", "      c"]


def test_tabs_go_to_the_next_stop():
    assert lines("\ta\nab\tc\nabcd\te") == ["    a", "ab  c", "abcd    e"]


def test_marks_have_no_meaning():
    text = "# not a title\n**not bold** _x_ `y`\n- no list\n<b>&amp;</b>"
    assert lines(text) == text.split("\n")
