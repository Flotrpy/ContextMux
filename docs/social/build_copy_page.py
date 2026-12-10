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


TEMPLATE = HERE / "copy_page_template.html"


def main() -> None:
    payload = json.dumps(data(), ensure_ascii=False).replace("</", "<\\/")
    html = (
        TEMPLATE.read_text()
        .replace("__DATA__", payload)
        .replace("__BASE__", json.dumps(DEFAULT_BASE))
        .replace("__BRANCH__", BRANCH)
    )
    out = HERE / "copy-page.html"
    out.write_text(html)
    print(f"wrote {out} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
