"""Measures how long the renderer takes. Run: python tests/speed.py"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from parse_md import parse_md  # noqa: E402
from parse_txt import parse_txt  # noqa: E402
from render import Renderer, Settings  # noqa: E402

LINE = "Türkçe ığüşöç, Deutsch äöüß and English words fill this line"


def text_with(lines: int, mark: object) -> str:
    # The mark makes every run a new document, so the compiler cannot reuse one.
    return "".join(f"{mark} {n} {LINE}\n" for n in range(lines))


def measure(label: str, work, times: int = 5) -> None:
    results = []
    for number in range(times):
        start = time.perf_counter()
        pages = work(number)
        results.append((time.perf_counter() - start) * 1000)
    print(f"{label:<34}{pages:>5} pages  median {statistics.median(results):>5.0f} ms  worst {max(results):>5.0f} ms")


def main() -> None:
    start = time.perf_counter()
    renderer = Renderer()
    print(f"start: {(time.perf_counter() - start) * 1000:.0f} ms")

    sample = (Path(__file__).parent / "sample.md").read_text("utf-8")

    def preview(document) -> int:
        return len(renderer.preview(document, Settings())[0])

    def pdf(document) -> int:
        return renderer.pdf(document, Settings()).count(b"/Type/Page/")

    for name, work in (("preview", preview), ("pdf", pdf)):
        measure(f"{name}, 1 page txt", lambda n: work(parse_txt(text_with(40, f"{name}{n}"), "t")))
        measure(f"{name}, 1 page md", lambda n: work(parse_md(f"{name}{n}\n\n{sample}", "t")))
        measure(f"{name}, 100 pages txt", lambda n: work(parse_txt(text_with(4700, f"{name}{n}"), "t")))


if __name__ == "__main__":
    main()
