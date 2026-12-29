# txt2PDF

Turn TXT and Markdown files into clean PDFs. A small Windows app that works offline.

![Settings and preview](docs/preview.png)

## Start

1. Install [Python](https://www.python.org/downloads/) 3.11 to 3.15. You need Windows 10 or 11.
2. Download this project: **Code > Download ZIP**, then unzip it. Or use `git clone`.
3. Double-click `txt2PDF.cmd` in the folder.

The first start needs the internet to install a few packages. It also puts a **txt2PDF icon on your desktop**. After that, just double-click the icon.

If you move the folder, double-click `txt2PDF.cmd` once more to correct the icon.

## Use

1. Drop a `.txt` or `.md` file on the window.
2. Pick the font, size and margins. The preview is the real PDF page.
3. Click **Download PDF** and choose where to save it.

![Start page](docs/open.png)

## Limits

- Files can be up to 10 MB. Very large files take longer.
- Pictures are not added. Their alt text is shown instead.
- HTML inside Markdown is shown as plain text.
- Emoji, some symbols, and scripts such as Arabic or Chinese are not supported.
- In TXT files, columns made with spaces or tabs line up only with the Mono font.

## Files

| Folder | What is in it |
|---|---|
| `src` | The app: Python code, the screen (`ui`) and the fonts (`fonts`) |
| `tests` | Tests |
| `docs` | Pictures for this page |

Run the tests:

```powershell
.venv\Scripts\python -m pip install -r tests\requirements.txt
.venv\Scripts\python -m pytest tests
```

## License

[MIT](LICENSE). The fonts in `src/fonts` use the SIL Open Font License.
