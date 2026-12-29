import codecs

import pytest

from reader import MAX_BYTES, ReadError, read

TURKISH = "ığüşöç İĞÜŞÖÇ"
GERMAN = "äöüß ÄÖÜ"
ENGLISH = "The quick brown fox"
ALL = f"{TURKISH}\n{GERMAN}\n{ENGLISH}\n"


@pytest.mark.parametrize(
    ("data", "encoding", "certain"),
    [
        (ALL.encode("utf-8"), "utf-8", True),
        (ALL.encode("utf-8-sig"), "utf-8", True),
        (codecs.BOM_UTF16_LE + ALL.encode("utf-16-le"), "utf-16", True),
        (codecs.BOM_UTF16_BE + ALL.encode("utf-16-be"), "utf-16", True),
        (ALL.encode("utf-16-le"), "utf-16", False),
        (ALL.encode("utf-16-be"), "utf-16", False),
        (ALL.encode("windows-1254"), "windows-1254", False),
    ],
)
def test_detects_encoding(data, encoding, certain):
    source = read("a.txt", data)
    assert (source.text, source.encoding, source.certain) == (ALL, encoding, certain)


def test_windows_1252():
    text = f"{GERMAN} – “Straße” €"
    assert read("a.txt", text.encode("windows-1252")).text == text
    source = read("a.txt", "Žižek".encode("windows-1252"))
    assert (source.text, source.encoding) == ("Žižek", "windows-1252")


def test_user_can_change_a_wrong_guess():
    data = "Það er ský".encode("windows-1252")
    assert read("a.txt", data).text != "Það er ský"
    assert read("a.txt", data, "windows-1252").text == "Það er ský"


def test_every_choice_decodes_any_bytes():
    for encoding in ("utf-8", "utf-16", "windows-1254", "windows-1252"):
        assert read("a.txt", b"abc \x81\xff\xfe xyz", encoding).text


def test_line_ends_and_control_characters():
    assert read("a.txt", b"a\r\nb\rc\n\td\x07\x0ce").text == "a\nb\nc\n\td\ne"


def test_name_parts():
    source = read("C:\\notlar\\Çığ notları.v2.MD", b"x")
    assert (source.name, source.stem, source.kind) == ("Çığ notları.v2.MD", "Çığ notları.v2", "md")


@pytest.mark.parametrize("name", ["a.docx", "a.pdf", "notes", ""])
def test_wrong_extension(name):
    with pytest.raises(ReadError, match="Only .txt and .md"):
        read(name, b"x")


@pytest.mark.parametrize("data", [b"", b"  \r\n\t\n", codecs.BOM_UTF8, codecs.BOM_UTF16_LE])
def test_empty_file(data):
    with pytest.raises(ReadError, match="empty"):
        read("a.md", data)


def test_size_limit():
    assert read("a.txt", b"x" * MAX_BYTES)
    with pytest.raises(ReadError, match="10 MB"):
        read("a.txt", b"x" * (MAX_BYTES + 1))


def test_binary_file_named_txt():
    with pytest.raises(ReadError, match="text file"):
        read("a.txt", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)))
