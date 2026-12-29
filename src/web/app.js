"use strict";

const MAX_BYTES = 10 * 1024 * 1024;
const SETTINGS_DELAY = 200;
const RETRY_PAUSE = 5000;
const MIN_SIZE = 8;
const MAX_SIZE = 18;

const $ = (id) => document.getElementById(id);
const form = $("settings");
const picker = $("picker");
const dropBox = $("drop-box");
const sheets = $("sheets");

let file = null; // {name, bytes}, kept in case the server forgets it
let doc = null; // {id, name, encoding, certain}
let size = 11;

/* Talking to the server */

class AppError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
  }
}

async function call(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { method: "POST", ...options });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new AppError("txt2PDF stopped working. Close it and open it again.");
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => ({}));
  throw new AppError(body.error || "Something went wrong. Please try again.", response.status);
}

function callJson(path, body, signal) {
  return call(path, { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
}

async function upload(source) {
  const headers = { "X-File-Name": encodeURIComponent(source.name) };
  return (await call("/api/files", { headers, body: source.bytes })).json();
}

/* The server keeps only the last few files. If it lost ours, send it again once. */
async function callForFile(action, body, signal) {
  const current = doc;
  try {
    return await callJson(`/api/files/${current.id}/${action}`, body, signal);
  } catch (error) {
    if (error.status !== 404 || doc !== current) throw error;
  }
  const { id, encoding } = await upload(file);
  if (doc !== current) throw new DOMException("Another file was opened", "AbortError");
  if (encoding !== current.encoding) await callJson(`/api/files/${id}/encoding`, { encoding: current.encoding });
  current.id = id;
  return callJson(`/api/files/${id}/${action}`, body, signal);
}

/* Messages */

const NOTE_TIME = 7000;
let noteTimer = 0;
let noteStays = false;

/* A message goes away by itself, unless its problem is still there. */
function say(error, stays = false) {
  if (error.name === "AbortError") return;
  clearTimeout(noteTimer);
  $("note").textContent = error.message;
  noteStays = stays;
  if (!stays) noteTimer = setTimeout(hush, NOTE_TIME);
}

function hush() {
  clearTimeout(noteTimer);
  $("note").textContent = "";
  noteStays = false;
}

/* Opening a file */

function check(source) {
  if (!/\.(txt|md)$/i.test(source.name)) {
    throw new AppError("Only .txt and .md files work here. Save your file as one of these and try again.");
  }
  if (source.size > MAX_BYTES) {
    throw new AppError("This file is over 10 MB. Split it into smaller files and try again.");
  }
  if (source.size === 0) throw new AppError("This file is empty. Add some text and try again.");
}

/* Read once. The file on disk may change or go away later. */
async function readBytes(source) {
  try {
    return await source.arrayBuffer();
  } catch {
    throw new AppError("This file could not be read. Choose it again.");
  }
}

let opening = 0;

function showOpening(busy) {
  $("drop-text").textContent = busy ? "opening your file" : "drop your file here";
  $("change").textContent = busy ? "opening" : "change";
}

async function open(source) {
  const turn = ++opening;
  hush();
  try {
    check(source);
    showOpening(true);
    const next = { name: source.name, bytes: await readBytes(source) };
    const opened = await upload(next);
    if (turn !== opening) return;
    file = next;
    doc = opened;
    showEditor();
  } catch (error) {
    if (turn === opening) say(error);
  }
  if (turn === opening) showOpening(false);
}

function showEditor() {
  document.body.dataset.screen = "edit";
  $("open-screen").hidden = true;
  $("edit-screen").hidden = false;
  $("file-name").textContent = doc.name;
  document.title = `${doc.name} - TXT2PDF`;
  $("file-name").title = doc.name;
  showEncoding();
  clearSheets();
  $("preview").scrollTop = 0;
  $("file-line").focus({ preventScroll: true });
  refresh();
}

function showEncoding() {
  $("encoding-row").hidden = doc.certain;
  $("encoding").value = doc.encoding;
}

/* One change at a time, so the server always ends with the last choice. */
let encodingWork = Promise.resolve();

$("encoding").addEventListener("change", (event) => {
  const encoding = event.target.value;
  const source = file;
  const isNewest = () => file === source && encodingWork === work;
  stopPreview();
  hush();
  const work = encodingWork.then(async () => {
    if (!isNewest()) return;
    try {
      const changed = await (await callForFile("encoding", { encoding })).json();
      if (file === source) doc = changed;
    } catch (error) {
      if (isNewest()) say(error);
    }
    if (!isNewest()) return;
    showEncoding();
    refresh();
  });
  encodingWork = work;
});

/* Choosing and dropping */

for (const id of ["choose", "change"]) {
  $(id).addEventListener("click", () => picker.click());
}

picker.addEventListener("change", () => {
  const [source] = picker.files;
  if (source) open(source);
  picker.value = ""; // so the same file can be chosen again
});

const hasFiles = (event) => event.dataTransfer?.types.includes("Files");

function hover(over) {
  dropBox.classList.toggle("over", over);
  $("drop-text").textContent = over ? "drop it now" : "drop your file here";
}

/* Without this, the browser would leave the app and open the dropped file. */
window.addEventListener("dragover", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  const overBox = dropBox.contains(event.target);
  event.dataTransfer.dropEffect = doc || overBox ? "copy" : "none";
  if (!doc && dropBox.classList.contains("over") !== overBox) hover(overBox);
});

window.addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) hover(false);
});

window.addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  hover(false);
  if (!doc && !dropBox.contains(event.target)) return;
  const { files } = event.dataTransfer;
  if (files.length === 1) open(files[0]);
  else say(new AppError("Drop one file at a time."));
});

/* Settings */

function settings() {
  const data = new FormData(form);
  return {
    font: data.get("font"),
    size,
    bold: data.has("bold"),
    italic: data.has("italic"),
    margin: data.get("margin"),
    page_numbers: data.has("page_numbers"),
  };
}

function setSize(next) {
  if (next < MIN_SIZE || next > MAX_SIZE) return;
  size = next;
  $("size").textContent = `${size} pt`;
  $("smaller").setAttribute("aria-disabled", String(size === MIN_SIZE));
  $("bigger").setAttribute("aria-disabled", String(size === MAX_SIZE));
  settingsChanged();
}

$("smaller").addEventListener("click", () => setSize(size - 1));
$("bigger").addEventListener("click", () => setSize(size + 1));
form.addEventListener("change", (event) => {
  if (event.target.name) settingsChanged();
});

/* Preview */

let timer = 0;
let turn = 0; // only the answer to the newest request may be shown
let request = null;
let preview = null; // {preview, pages, more}
let lastRetry = -Infinity;

function stopPreview() {
  clearTimeout(timer);
  request?.abort();
  turn += 1;
}

function settingsChanged() {
  stopPreview();
  timer = setTimeout(refresh, SETTINGS_DELAY);
}

async function refresh() {
  stopPreview();
  const mine = turn;
  request = new AbortController();
  try {
    const answer = await (await callForFile("preview", settings(), request.signal)).json();
    if (mine !== turn) return;
    if (noteStays) hush();
    showPreview(answer);
  } catch (error) {
    if (mine === turn && error.status !== 409) say(error, true);
  }
}

/* Only pages near the visible part are loaded. Pages far away are let go again. */
const watcher = new IntersectionObserver(
  (entries) => {
    for (const { target, isIntersecting } of entries) {
      target.near = isIntersecting;
      if (isIntersecting) loadPage(target);
      else target.replaceChildren();
    }
  },
  { root: $("preview"), rootMargin: "1200px 0px" },
);

function clearSheets() {
  preview = null;
  $("more").hidden = true;
  $("status").textContent = "";
  watcher.disconnect();
  sheets.replaceChildren();
  addSheet(); // an empty page to look at until the first answer
}

function addSheet() {
  const sheet = document.createElement("div");
  sheet.className = "sheet";
  sheet.number = sheets.children.length + 1;
  sheets.append(sheet);
  watcher.observe(sheet);
}

function showPreview(answer) {
  preview = answer;
  while (sheets.children.length > answer.pages) {
    watcher.unobserve(sheets.lastChild);
    sheets.lastChild.remove();
  }
  while (sheets.children.length < answer.pages) addSheet();
  for (const sheet of sheets.children) if (sheet.near) loadPage(sheet);
  $("more").hidden = !answer.more;
  $("more").textContent = `This is a long file. You see the first ${answer.pages} pages here, the PDF has them all.`;
  $("status").textContent = `Preview ready, ${answer.pages} ${answer.pages === 1 ? "page" : "pages"}.`;
}

/* The old picture stays until the new one is ready, so nothing flickers. */
function loadPage(sheet) {
  if (!preview) return;
  const source = preview;
  const image = new Image();
  image.alt = `Page ${sheet.number} of ${source.pages}`;
  image.addEventListener("load", () => {
    if (preview === source && sheet.near) sheet.replaceChildren(image);
  });
  image.addEventListener("error", () => {
    if (preview !== source || !sheet.near) return;
    // The server may have dropped this preview. Ask again, but not in a loop.
    preview = null;
    if (performance.now() - lastRetry > RETRY_PAUSE) {
      lastRetry = performance.now();
      refresh();
    } else {
      say(new AppError("Some pages did not load. Change a setting to try again."), true);
    }
  });
  image.src = `/api/previews/${source.preview}/${sheet.number}.svg`;
}

/* Download */

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("download");
  if (button.getAttribute("aria-disabled") === "true") return;
  button.setAttribute("aria-disabled", "true");
  button.textContent = "One moment";
  hush();
  try {
    await encodingWork;
    const name = doc.name.replace(/\.[^.]*$/, "") + ".pdf";
    const url = URL.createObjectURL(await (await callForFile("pdf", settings())).blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    say(error);
  }
  button.textContent = "Download PDF";
  button.setAttribute("aria-disabled", "false");
});
