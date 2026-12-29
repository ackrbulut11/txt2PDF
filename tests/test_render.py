import io
import re
import threading

import pytest
from pypdf import PdfReader

import render
from document import Document, PlainLines
from parse_md import parse_md
from parse_txt import parse_txt
from render import Renderer, Settings, Superseded

LETTERS = ["ığüşöç", "İĞÜŞÖÇ", "äöüß", "ÄÖÜ", "The quick brown fox"]


@pytest.fixture(scope="module")
def renderer():
    return Renderer()


@pytest.fixture(scope="module")
def read_pdf(renderer):
    def read(document, **settings):
        return PdfReader(io.BytesIO(renderer.pdf(document, Settings(**settings))))

    return read


def lefts_of(page):
    """The left edge of each piece of text, in points."""
    lefts = {}

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            lefts[text.strip()] = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]

    page.extract_text(visitor_text=visit)
    return lefts


def text_of(pdf):
    return "\n".join(page.extract_text() for page in pdf.pages)


def fonts_of(pdf):
    return {
        str(font.get_object()["/BaseFont"]).split("+")[-1]
        for page in pdf.pages
        for font in page["/Resources"]["/Font"].values()
    }


@pytest.mark.parametrize("font", ["serif", "sans", "mono"])
@pytest.mark.parametrize("style", [{}, {"bold": True}, {"italic": True}, {"bold": True, "italic": True}])
def test_letters_of_three_languages(read_pdf, font, style):
    text = "\n".join(LETTERS)
    for document in (parse_txt(text, "t"), parse_md(text.replace("\n", "\n\n"), "t")):
        found = text_of(read_pdf(document, font=font, **style))
        for letters in LETTERS:
            assert letters in found


def test_whole_text_styles_pick_the_right_font_files(read_pdf):
    document = parse_txt("abc", "t")
    names = {
        (bold, italic): fonts_of(read_pdf(document, font="sans", bold=bold, italic=italic))
        for bold in (False, True)
        for italic in (False, True)
    }
    assert names == {
        (False, False): {"NotoSans-Regular"},
        (True, False): {"NotoSans-Bold"},
        (False, True): {"NotoSans-Italic"},
        (True, True): {"NotoSans-BoldItalic"},
    }


SPECIAL = [
    r'#let x = 1 #x #panic("no") #read("app.py")',
    r"$x^2$ $ sum $ *a* _b_ @ref <label> \ \n \u{41} \#",
    r"[a] ] [ ) ( { } #[ ]) // c /* d */ `e` ```f``` ~ -- --- ...",
    "= head + item / term: x 'q' \"q\" & < > %",
]


@pytest.mark.parametrize("line", SPECIAL)
def test_special_characters_are_only_text(read_pdf, line):
    joined = re.sub(r"\s+", "", line)
    assert joined in re.sub(r"\s+", "", text_of(read_pdf(parse_txt(line, line), size=8)))
    fenced = "~~~\n" + line + "\n~~~"
    assert joined in re.sub(r"\s+", "", text_of(read_pdf(parse_md(fenced, line), size=8)))


def test_markdown_with_typst_code(read_pdf):
    text = "# #a $b$\n\n- @c [d]\n\n| #e | \\f |\n|--|--|\n| $g | `#h` |\n\n[#i](https://x.y/#j)"
    found = text_of(read_pdf(parse_md(text, "#t")))
    for part in ("#a $b$", "@c [d]", "#e", "\\f", "$g", "#h", "#i"):
        assert part in found


def test_nested_list_goes_deeper(read_pdf):
    pdf = read_pdf(parse_md("- item1\n  - item2\n    1. item3\n- item4", "t"))
    lefts = lefts_of(pdf.pages[0])
    assert lefts["item1"] == lefts["item4"] < lefts["item2"] < lefts["item3"]


@pytest.mark.parametrize(
    "text",
    [
        "".join("  " * n + f"- item{n}\n" for n in range(40)),
        "> " * 40 + "item39",
        "> - " * 20 + "item39\n",
    ],
)
def test_very_deep_nesting_keeps_the_text(read_pdf, text):
    assert "item39" in text_of(read_pdf(parse_md(text, "t"), size=18, margin="wide"))


def test_lines_blank_lines_and_indents(read_pdf):
    found = text_of(read_pdf(parse_txt("a\n\n    b\n  c  d", "t"), page_numbers=False))
    assert [line.rstrip() for line in found.split("\n")] == ["a", "", "    b", "  c  d"]


def right_edge(pdf):
    """The widest line, counted in letters of a font where all are 0.6 em wide."""
    return max(len(line.rstrip()) for line in text_of(pdf).split("\n"))


def test_long_line_breaks_between_words(read_pdf):
    text = " ".join(f"kelime{n}" for n in range(200))
    pdf = read_pdf(parse_txt(text, "t"), font="mono", page_numbers=False)
    assert re.sub(r"\s+", " ", text_of(pdf)).strip() == text
    assert right_edge(pdf) <= 160 / 25.4 * 72 / (11 * 0.6)


@pytest.mark.parametrize("before", ["", "> ", "- ", "- - - ", "    ", "| a | b |\n|---|---|\n| c | "])
def test_very_long_word_stays_on_the_page(read_pdf, before):
    word = "https://example.com/" + "abcdefghij" * 40
    parse = parse_md if before else parse_txt
    pdf = read_pdf(parse(before + word, "t"), font="mono", page_numbers=False)
    assert word in re.sub(r"\s+", "", text_of(pdf))
    size = 9.9 if before == "    " else 11  # code is a little smaller
    assert right_edge(pdf) <= 160 / 25.4 * 72 / (size * 0.6)


@pytest.mark.parametrize(("margin", "millimetres"), [("narrow", 15), ("normal", 25), ("wide", 35)])
def test_margins_and_a4(read_pdf, margin, millimetres):
    page = read_pdf(parse_txt("x", "t"), margin=margin, page_numbers=False).pages[0]
    assert lefts_of(page)["x"] == pytest.approx(millimetres / 25.4 * 72, abs=0.5)
    assert [float(x) for x in page.mediabox[2:]] == pytest.approx([595.28, 841.89], abs=0.1)


def test_page_numbers(read_pdf):
    document = parse_txt("x\n" * 100, "t")
    pages = read_pdf(document).pages
    assert [page.extract_text().split()[-1] for page in pages] == ["1", "2", "3"][: len(pages)]
    assert all(set(page.extract_text().split()) == {"x"} for page in read_pdf(document, page_numbers=False).pages)


def test_links_can_be_clicked(read_pdf):
    [page] = read_pdf(parse_md("[a](https://example.com/x) [b](file:///c:/x)", "t")).pages
    links = [note.get_object()["/A"]["/URI"] for note in page["/Annots"]]
    assert links == ["https://example.com/x"]


def test_preview_has_the_same_pages_as_the_pdf(renderer, read_pdf):
    document = parse_txt("x\n" * 200, "t")
    pages, more = renderer.preview(document, Settings())
    assert len(pages) == len(read_pdf(document).pages) and not more
    assert all(page.startswith(b"<svg") for page in pages)


@pytest.mark.parametrize("size", [8, 18])
@pytest.mark.parametrize("line", ["x", "word " * 100])
def test_preview_of_a_long_document_is_cut(renderer, monkeypatch, line, size):
    monkeypatch.setattr(render, "PREVIEW_PAGES", 3)
    settings = Settings(size=size, margin="narrow")
    long = Document("t", [PlainLines([line] * 2000)])
    pages, more = renderer.preview(long, settings)
    assert (len(pages), more) == (3, True)
    monkeypatch.setattr(render, "PREVIEW_PAGES", 10_000)
    assert renderer.preview(long, settings)[0][:3] == pages


def test_two_requests_at_once(renderer):
    results = []

    def work(number):
        results.append(renderer.pdf(parse_txt(f"line {number}\n" * 300, "t"), Settings())[:4])

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [b"%PDF"] * 8


def test_old_request_is_skipped(renderer):
    with pytest.raises(Superseded):
        renderer.preview(parse_txt("x", "t"), Settings(), still_wanted=lambda: False)


def test_narrow_table_columns_do_not_overlap(read_pdf):
    words = ["Başlangıç", "Sorumlu", "Gerçekleştirilenler", "Karşılaştırma", "Değerlendirme", "Tamamlanmamış"]
    row = "| " + " | ".join(words) + " |\n"
    pdf = read_pdf(parse_md(row + "|---" * 6 + "|\n" + row, "t"), size=18, margin="wide", page_numbers=False)
    # Words that are too wide continue on the next line of their own cell.
    lines = [line for line in text_of(pdf).split("\n") if line.strip()]
    assert len(lines) > 12
    assert max(lefts_of(pdf.pages[0]).values()) < 595 - 99


def test_long_word_in_a_heading_wraps(read_pdf):
    word = "Donaudampfschifffahrtsgesellschaft"
    pdf = read_pdf(parse_md(f"# {word}", "t"), size=18, margin="wide", page_numbers=False)
    lines = text_of(pdf).split()
    assert len(lines) > 1 and "".join(lines) == word


def test_non_breaking_spaces_can_wrap(read_pdf):
    text = "\u00a0".join(["kelime"] * 40)
    pdf = read_pdf(parse_txt(text, "t"), font="mono", page_numbers=False)
    assert text_of(pdf).count("kelime") == 40 and right_edge(pdf) <= 68


def test_very_long_link_keeps_its_text(read_pdf):
    document = parse_md(f"[click](https://e.com/{'a' * 9000})", "t")
    assert "click" in text_of(read_pdf(document))


def test_flattened_items_get_their_own_lines(read_pdf):
    text = "".join("  " * n + f"- L{n}a\n" + "  " * n + f"- L{n}b\n" for n in range(13))
    lines = [line.split()[-1] for line in text_of(read_pdf(parse_md(text, "t"))).split("\n") if "L" in line]
    assert len(lines) == 26


def test_preview_of_one_long_list_is_cut(renderer, monkeypatch):
    monkeypatch.setattr(render, "PREVIEW_PAGES", 3)
    document = parse_md("- word\n" * 5000, "t")
    pages, more = renderer.preview(document, Settings())
    assert (len(pages), more) == (3, True)
    assert len(render._first_blocks(document.blocks, 300)[0][0].items) == 300


def test_list_keeps_its_distance_from_a_paragraph(read_pdf):
    heights = {}

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            heights[text.strip()] = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]

    read_pdf(parse_md("above\n\n- one\n- two", "t")).pages[0].extract_text(visitor_text=visit)
    assert abs(heights["above"] - heights["one"]) > abs(heights["one"] - heights["two"]) + 3
