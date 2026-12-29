# txt2PDF

Turn TXT and Markdown files into clean PDFs. It runs on your own computer and works offline.

![Settings and preview](docs/preview.jpg)

## Start

You need Windows and [Python 3.11 or newer](https://www.python.org/downloads/) (or [uv](https://docs.astral.sh/uv/)).

```powershell
git clone https://github.com/ackrbulut11/txt2PDF.git
cd txt2PDF
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first start needs the internet to install a few packages. After that it works offline. Your browser opens by itself.

## Use

1. Drop a `.txt` or `.md` file on the page.
2. Pick the font, size and margins. The preview is the real PDF page.
3. Click **Download PDF**.

![Start page](docs/open.jpg)

## Limits

- Files can be up to 10 MB. Very large files take longer.
- Pictures are not added. Their alt text is shown instead.
- HTML inside Markdown is shown as plain text.
- Emoji, some symbols, and scripts such as Arabic or Chinese are not supported.
- In TXT files, columns made with spaces or tabs line up only with the Mono font.

## Tests

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

## License

[MIT](LICENSE). The fonts in `fonts/` use the SIL Open Font License.
