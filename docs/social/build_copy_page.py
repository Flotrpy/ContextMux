"""Build docs/social/copy-page.html: one copy-and-paste page for every launch post.

Reads docs/social/posts/*.md and docs/images/alt.json. Posts use {{IMG}} for the image base
URL, which the page replaces with the URL typed at the top when copying.

Usage:  python3 docs/social/build_copy_page.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
POSTS = HERE / "posts"
IMAGES = HERE.parent / "images"
BRANCH = "claude/friendly-fermat-ij3kti"
DEFAULT_BASE = f"https://raw.githubusercontent.com/Flotrpy/ContextMux/{BRANCH}/docs/images"
IMAGE_ORDER = [
    "01-hero.png",
    "02-locomo-budgets.png",
    "03-versions.png",
    "04-dev-steps.png",
    "05-by-type.png",
    "06-pipeline.png",
    "07-context.png",
    "square-hero.png",
]


def read(name: str) -> str:
    return (POSTS / name).read_text().strip()


def headers(text: str) -> tuple[dict[str, str], str]:
    """Leading `Key: value` lines, then the rest after the first blank line."""
    head, _, body = text.partition("\n\n")
    meta = {}
    for line in head.splitlines():
        key, _, val = line.partition(":")
        meta[key.strip().lower()] = val.strip()
    return meta, body.strip()


def devto() -> dict[str, str]:
    text = read("devto.md")
    _, front, body = text.split("---", 2)
    front = front.strip()
    meta = dict(line.split(": ", 1) for line in front.splitlines())
    return {"title": meta["title"], "tags": meta["tags"], "front": front, "body": body.strip()}


def x_thread() -> list[dict[str, object]]:
    parts = [p.strip() for p in read("x-thread.md").split("\n---\n")]
    out = []
    for i, p in enumerate(parts, 1):
        lines = p.splitlines()
        image = lines[0].split(":", 1)[1].strip() if lines[0].startswith("image:") else ""
        text = "\n".join(lines[1:] if lines[0].startswith("image:") else lines).strip()
        out.append({"label": f"{i}/{len(parts)}", "image": image or None, "text": text})
    return out


def data() -> dict[str, object]:
    hn_meta, hn_comment = headers(read("hn.md"))
    rd_meta, rd_body = headers(read("reddit.md"))
    alt = json.loads((IMAGES / "alt.json").read_text())
    return {
        "devto": devto(),
        "x": x_thread(),
        "bluesky": read("bluesky.md"),
        "linkedin": read("linkedin.md"),
        "hn": {"title": hn_meta["title"], "url": hn_meta["url"], "comment": hn_comment},
        "reddit": {"sub": rd_meta["subreddit"], "title": rd_meta["title"], "body": rd_body},
        "images": [{"file": f, "alt": alt[f]} for f in IMAGE_ORDER if f in alt],
    }


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ContextMux launch posts: copy and paste</title>
<meta name="claude:search" content="A copy-and-paste page of launch posts for ContextMux, an open-source tool that sorts long AI chats into topic threads. Tabs hold ready-to-paste text for DEV Community, X, Bluesky, LinkedIn, Hacker News and Reddit, each with a Copy button and a live character count, plus a table of image alt text. Plain white layout with thin grey borders, like a press kit or social media copy deck.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root { --bg:#fff; --ink:#111; --muted:#555; --line:#d9d9d9; --panel:#f4f5f7; --accent:#0072B2; --warn:#b00020; --ok:#006b4f; }
  @media (prefers-color-scheme: dark) { :root:not([data-theme=light]) { --bg:#191919; --ink:#efefef; --muted:#a3a3a3; --line:#333; --panel:#242424; --accent:#4da3e0; --warn:#ff6b6b; --ok:#3ddc97; } }
  :root[data-theme=dark] { --bg:#191919; --ink:#efefef; --muted:#a3a3a3; --line:#333; --panel:#242424; --accent:#4da3e0; --warn:#ff6b6b; --ok:#3ddc97; }
  * { box-sizing: border-box; min-width: 0; }
  body { margin:0; background:var(--bg); color:var(--ink); font: 15px/1.55 Inter, system-ui, -apple-system, "Segoe UI", sans-serif; overflow-x: clip; }
  .wrap { max-width: 920px; margin: 0 auto; padding: 40px 20px 80px; }
  h1 { font-size: 26px; line-height: 1.2; margin: 0 0 6px; font-weight: 650; letter-spacing: -0.01em; }
  .sub { color: var(--muted); margin: 0 0 24px; }
  .base { display:flex; gap:10px; align-items:center; flex-wrap:wrap; padding:14px 16px; background:var(--panel); border:1px solid var(--line); border-radius:6px; margin-bottom:24px; }
  .base label { font-weight:600; font-size:13px; }
  .base input { flex:1; min-width:240px; font: 16px ui-monospace, "JetBrains Mono", Menlo, monospace; padding:7px 9px; border:1px solid var(--line); border-radius:4px; background:var(--bg); color:var(--ink); }
  .base .hint { flex-basis:100%; font-size:13px; color:var(--muted); margin:0; }
  .base code { overflow-wrap:anywhere; }
  nav { display:flex; gap:2px; border-bottom:1px solid var(--line); margin-bottom:24px; overflow-x:auto; }
  nav button { appearance:none; background:none; border:0; border-bottom:2px solid transparent; padding:10px 14px; min-height:44px; font:inherit; font-weight:500; color:var(--muted); cursor:pointer; white-space:nowrap; }
  nav button[aria-selected="true"] { color:var(--ink); border-bottom-color:var(--ink); }
  nav button:focus-visible, .btn:focus-visible, .base input:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
  section[hidden] { display:none; }
  .block { margin-bottom:22px; }
  .row { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:6px; flex-wrap:wrap; }
  .label { font-weight:600; font-size:13px; }
  .meta { font-size:13px; color:var(--muted); white-space:nowrap; }
  .meta.over { color:var(--warn); font-weight:600; }
  pre.text { margin:0; padding:14px 16px; background:var(--panel); border:1px solid var(--line); border-radius:6px; white-space:pre-wrap; word-wrap:break-word; font: 13px/1.6 ui-monospace, "JetBrains Mono", Menlo, monospace; max-height:440px; overflow:auto; }
  pre.text.short { max-height:none; }
  .btn { appearance:none; font:inherit; font-size:13px; font-weight:600; padding:7px 14px; min-height:36px; border:1px solid var(--ink); border-radius:4px; background:var(--ink); color:var(--bg); cursor:pointer; }
  .btn.ghost { background:transparent; color:var(--ink); border-color:var(--line); }
  .btn.ghost:hover { background:var(--panel); }
  .btn.done { background:var(--ok); border-color:var(--ok); color:#fff; }
  .tweet { border:1px solid var(--line); border-radius:6px; padding:14px 16px; margin-bottom:12px; }
  .tweet .top { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:8px; flex-wrap:wrap; }
  .tweet p { margin:0 0 10px; white-space:pre-wrap; }
  .chip { display:inline-block; font:13px ui-monospace, Menlo, monospace; background:var(--panel); border:1px solid var(--line); border-radius:3px; padding:2px 7px; color:var(--muted); }
  ol.steps { margin:0 0 22px; padding-left:20px; color:var(--muted); font-size:14px; }
  ol.steps li { margin:2px 0; }
  .scroll { overflow-x:auto; }
  table { width:100%; border-collapse:collapse; font-size:13.5px; }
  th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { font-size:13px; color:var(--muted); font-weight:600; }
  td code { font: 13px ui-monospace, Menlo, monospace; }
  td.actions { white-space:nowrap; }
  .note { font-size:13px; color:var(--muted); border-left:3px solid var(--line); padding:2px 0 2px 12px; margin:0 0 22px; }
  footer { margin-top:48px; color:var(--muted); font-size:13px; }
  @media (max-width:600px) { td.actions { white-space:normal; } td.actions .btn { margin:2px 0; } }
</style>
</head>
<body>
<div class="wrap">
  <h1>ContextMux launch posts</h1>
  <p class="sub">Ready-to-paste copy for DEV, X, Bluesky, LinkedIn, Hacker News and Reddit. Every number comes from a real run in the repo; limits are stated in each post.</p>

  <div class="base">
    <label for="base">Image base URL</label>
    <input id="base" type="text" spellcheck="false" autocomplete="off">
    <p class="hint">Where the images are hosted. It starts on the working branch; after merging, change <code>__BRANCH__</code> to <code>main</code>. On DEV you can also drag the files from <code>docs/images/</code> into the editor instead.</p>
  </div>

  <nav role="tablist" id="tabs"></nav>
  <div id="panels"></div>
  <footer>Source files: <code>docs/social/posts/</code>. Rebuild this page with <code>python3 docs/social/build_copy_page.py</code>.</footer>
</div>

<script>
{
const DATA = __DATA__;
const DEFAULT_BASE = __BASE__;
const KEY = "contextmux-base";
const baseInput = document.getElementById("base");
try { baseInput.value = localStorage.getItem(KEY) || DEFAULT_BASE; } catch (e) { baseInput.value = DEFAULT_BASE; }
const sub = (t) => t.split("{{IMG}}").join(baseInput.value.trim().replace(/\/+$/, ""));

async function copyText(text, btn) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (e) {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (e2) {}
    document.body.removeChild(ta);
  }
  const old = btn.dataset.label || btn.textContent;
  btn.dataset.label = old;
  btn.textContent = ok ? "Copied" : "Press Ctrl/Cmd+C";
  btn.classList.toggle("done", ok);
  setTimeout(() => { btn.textContent = old; btn.classList.remove("done"); }, 1600);
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v; else e.setAttribute(k, v);
  }
  for (const kid of kids) e.append(kid);
  return e;
}

// A copyable block: label, character count, button, and the text (re-evaluated at click time).
function block(label, getText, opts = {}) {
  const pre = el("pre", { class: "text" + (opts.short ? " short" : "") });
  const meta = el("span", { class: "meta" });
  const btn = el("button", { class: "btn", type: "button", text: opts.button || "Copy" });
  const refresh = () => {
    const t = getText();
    pre.textContent = t;
    if (opts.limit) { meta.textContent = `${t.length} / ${opts.limit}`; meta.classList.toggle("over", t.length > opts.limit); }
    else meta.textContent = `${t.length.toLocaleString()} characters`;
  };
  btn.addEventListener("click", () => copyText(getText(), btn));
  refresh();
  const wrap = el("div", { class: "block" }, el("div", { class: "row" }, el("span", { class: "label", text: label }), el("span", {}, meta, document.createTextNode("  "), btn)), pre);
  wrap.refresh = refresh;
  return wrap;
}

const blocks = [];
const reg = (b) => { blocks.push(b); return b; };

function devPanel() {
  const d = DATA.devto, p = el("section");
  p.append(el("ol", { class: "steps" },
    el("li", { text: "On dev.to choose Create Post, then paste the title and the tags." }),
    el("li", { text: "Paste the body into the editor (Markdown). Images load from the base URL above." }),
    el("li", { text: "Use the front-matter version instead if your editor is set to the v1 (front matter) mode." }),
    el("li", { text: "Preview, then publish. Post the HN and X posts after it is live." })));
  p.append(reg(block("Title", () => d.title, { short: true })));
  p.append(reg(block("Tags (DEV allows four)", () => d.tags, { short: true })));
  p.append(reg(block("Body (Markdown)", () => sub(d.body), { button: "Copy body" })));
  p.append(reg(block("Everything with front matter", () => sub("---\n" + d.front + "\n---\n\n" + d.body), { button: "Copy with front matter" })));
  return p;
}

function xPanel() {
  const p = el("section");
  p.append(el("p", { class: "note", text: "Post as a thread: paste each one as its own post and attach the named image. Counts are under 280." }));
  DATA.x.forEach((t) => {
    const meta = el("span", { class: "meta", text: `${t.text.length} / 280` });
    if (t.text.length > 280) meta.classList.add("over");
    const btn = el("button", { class: "btn", type: "button", text: "Copy" });
    btn.addEventListener("click", () => copyText(t.text, btn));
    const top = el("div", { class: "top" }, el("span", {}, el("strong", { text: t.label }), document.createTextNode("  "), t.image ? el("span", { class: "chip", text: "attach " + t.image }) : document.createTextNode("")), el("span", {}, meta, document.createTextNode("  "), btn));
    p.append(el("div", { class: "tweet" }, top, el("p", { text: t.text })));
  });
  return p;
}

const simple = (label, text, limit, note) => () => {
  const p = el("section");
  if (note) p.append(el("p", { class: "note", text: note }));
  p.append(reg(block(label, () => text, { limit })));
  return p;
};

function hnPanel() {
  const h = DATA.hn, p = el("section");
  p.append(el("p", { class: "note", text: "Submit the title and URL, then add the first comment right away. Hacker News titles are limited to 80 characters." }));
  p.append(reg(block("Title", () => h.title, { limit: 80, short: true })));
  p.append(reg(block("URL", () => h.url, { short: true })));
  p.append(reg(block("First comment", () => h.comment)));
  return p;
}

function redditPanel() {
  const r = DATA.reddit, p = el("section");
  p.append(el("p", { class: "note", text: r.sub }));
  p.append(reg(block("Title", () => r.title, { limit: 300, short: true })));
  p.append(reg(block("Body", () => r.body)));
  return p;
}

function imagesPanel() {
  const p = el("section");
  p.append(el("p", { class: "note", text: "Files live in docs/images/ (light) and docs/images/dark/. Vector SVG and PDF versions are in docs/images/vector/. Copy the alt text into each post's alt-text field." }));
  const t = el("table"), thead = el("thead", {}, el("tr", {}, ...["File", "Alt text", ""].map((h) => el("th", { text: h })))), tb = el("tbody");
  DATA.images.forEach((im) => {
    const btn = el("button", { class: "btn ghost", type: "button", text: "Copy alt" });
    btn.addEventListener("click", () => copyText(im.alt, btn));
    const urlBtn = el("button", { class: "btn ghost", type: "button", text: "Copy URL" });
    urlBtn.addEventListener("click", () => copyText(sub("{{IMG}}/" + im.file), urlBtn));
    tb.append(el("tr", {}, el("td", {}, el("code", { text: im.file })), el("td", { text: im.alt }), el("td", { class: "actions" }, btn, document.createTextNode(" "), urlBtn)));
  });
  t.append(thead, tb); p.append(el("div", { class: "scroll" }, t));
  return p;
}

const TABS = [
  ["dev", "DEV Community", devPanel],
  ["x", "X thread", xPanel],
  ["bluesky", "Bluesky", simple("Post", DATA.bluesky, 300)],
  ["linkedin", "LinkedIn", simple("Post", DATA.linkedin, 3000)],
  ["hn", "Hacker News", hnPanel],
  ["reddit", "Reddit", redditPanel],
  ["images", "Images and alt text", imagesPanel],
];
const tabs = document.getElementById("tabs"), panels = document.getElementById("panels");
TABS.forEach(([id, label, build]) => {
  const b = el("button", { role: "tab", type: "button", id: "tab-" + id, "aria-controls": "panel-" + id, text: label });
  b.addEventListener("click", () => show(id));
  tabs.append(b);
  const s = build(); s.id = "panel-" + id; s.setAttribute("role", "tabpanel"); s.hidden = true;
  panels.append(s);
});
function show(id) {
  if (!TABS.some((t) => t[0] === id)) id = "dev";
  TABS.forEach(([t]) => {
    document.getElementById("panel-" + t).hidden = t !== id;
    document.getElementById("tab-" + t).setAttribute("aria-selected", String(t === id));
  });
  if (location.hash !== "#" + id) history.replaceState(null, "", "#" + id);
}
window.addEventListener("hashchange", () => show(location.hash.slice(1)));
baseInput.addEventListener("input", () => {
  try { localStorage.setItem(KEY, baseInput.value); } catch (e) {}
  blocks.forEach((b) => b.refresh());
});
show(location.hash.slice(1) || "dev");
}
</script>
</body>
</html>
"""


def main() -> None:
    payload = json.dumps(data(), ensure_ascii=False).replace("</", "<\\/")
    html = (
        PAGE.replace("__DATA__", payload)
        .replace("__BASE__", json.dumps(DEFAULT_BASE))
        .replace("__BRANCH__", BRANCH)
    )
    out = HERE / "copy-page.html"
    out.write_text(html)
    print(f"wrote {out} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
