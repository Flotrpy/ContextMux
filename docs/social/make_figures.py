"""Figures for the ContextMux write-up, drawn from the result files in this repository.

Every number comes from bench/results (and, for older versions, from the same files at the
commits that produced them). Writes docs/images/*.png (light, 3200 px wide),
docs/images/dark/*.png and docs/images/vector/*.svg|pdf, plus docs/images/alt.json.

Usage:  uv run --with matplotlib python docs/social/make_figures.py
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "images"
LOC = ROOT / "bench" / "results" / "locomo"
REPO = "github.com/Flotrpy/ContextMux"

# Okabe-Ito, one fixed colour per series.
BLUE, ORANGE, SKY, GREY, VERMILION = "#0072B2", "#E69F00", "#56B4E9", "#8C8C8C", "#D55E00"
THEMES = {
    "light": {
        "bg": "#ffffff",
        "ink": "#111111",
        "muted": "#4a4a4a",
        "line": "#cfcfcf",
        "panel": "#f4f5f7",
        "blue": BLUE,
    },
    "dark": {
        "bg": "#191919",
        "ink": "#efefef",
        "muted": "#b5b5b5",
        "line": "#444444",
        "panel": "#242424",
        "blue": "#4da3e0",
    },
}
for f in font_manager.findSystemFonts():
    if "Inter" in Path(f).name:
        font_manager.fontManager.addfont(f)
plt.rcParams.update(
    {"font.family": ["Inter", "DejaVu Sans"], "svg.fonttype": "none", "pdf.fonttype": 42}
)


# ------------------------------------------------------------------ data
def locomo(tag: str) -> dict:
    return json.loads((LOC / f"summary-{tag}-heldout-samples-2-9.json").read_text())


def recall(s: dict, cond: str, budget: int) -> float:
    return s["conditions"][cond][str(budget)]["recall_all"]


def tangle_at(commit: str | None, path: str = "bench/results/summary.json") -> dict:
    if commit is None:
        return json.loads((ROOT / path).read_text())
    raw = subprocess.run(
        ["git", "show", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    return json.loads(raw)


def tuning_rows() -> list[tuple[str, str, str]]:
    """(change, search embedder, LoCoMo dev cell) rows of the v0.3 table in TUNING.md."""
    text = (ROOT / "bench" / "results" / "TUNING.md").read_text()
    part = text[text.index("## v0.3 dev runs") :]
    rows = []
    for line in part.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0] not in ("Change",) and not cells[0].startswith("---"):
            rows.append((cells[0], cells[1], cells[5]))
    return rows


NEU = locomo("v0.3-bge-base")
HASH = locomo("v0.3-hash")
V2 = locomo("v0.2-hash")
V1 = locomo("v0.1-hash")
BUDGETS = [1000, 2000, 4000, 8000]
T_NOW = tangle_at(None)
T_V1 = tangle_at("18a5fcc")
T_V2 = tangle_at("fbe9815")


def tangle_recall(s: dict, budget: int = 1000) -> float:
    return s["conditions"]["contextmux_threads"][str(budget)]["evidence_recall"]


TYPE_N = Counter()
for line in (LOC / "raw-v0.3-bge-base-heldout-samples-2-9.jsonl").read_text().splitlines():
    r = json.loads(line)
    if r["condition"] == "contextmux" and r["budget"] == 4000:
        TYPE_N[r["type"]] += 1
N_Q = NEU["questions_per_condition_budget"]


# ------------------------------------------------------------------ helpers
def frame(fig, t: dict, n: int, headline: str, sub: str, source: str) -> None:
    fig.patch.set_facecolor(t["bg"])
    fig.text(0.04, 0.955, f"Figure {n}", color=t["muted"], fontsize=10, va="top")
    fig.text(0.04, 0.915, headline, color=t["ink"], fontsize=15, weight=600, va="top")
    fig.text(0.04, 0.855, sub, color=t["muted"], fontsize=10.5, va="top")
    fig.text(0.04, 0.03, source, color=t["muted"], fontsize=8.5, va="bottom")


def style_ax(ax, t: dict) -> None:
    ax.set_facecolor(t["bg"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(t["line"])
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=t["muted"], labelsize=9, length=3, width=0.6)


def save(fig, name: str, theme: str) -> None:
    if theme == "light":
        fig.savefig(OUT / f"{name}.png", dpi=400, facecolor=fig.get_facecolor())
        (OUT / "vector").mkdir(parents=True, exist_ok=True)
        fig.savefig(OUT / "vector" / f"{name}.svg", facecolor=fig.get_facecolor())
        fig.savefig(OUT / "vector" / f"{name}.pdf", facecolor=fig.get_facecolor())
    else:
        (OUT / "dark").mkdir(parents=True, exist_ok=True)
        fig.savefig(OUT / "dark" / f"{name}.png", dpi=400, facecolor=fig.get_facecolor())
    plt.close(fig)


def f3(x: float) -> str:
    return f"{x:.3f}"


# ------------------------------------------------------------------ figures
ALT: dict[str, str] = {}


def fig_budgets(t: dict, theme: str) -> None:
    fig = plt.figure(figsize=(8, 5.2))
    cm = [recall(NEU, "contextmux", b) for b in BUDGETS]
    vec = [recall(NEU, "vector_rag", b) for b in BUDGETS]
    hsh = [recall(HASH, "contextmux", b) for b in BUDGETS]
    full = [recall(NEU, "truncate", b) for b in BUDGETS]
    wins = sum(c > v for c, v in zip(cm, vec, strict=True))
    head = (
        f"Same search model, more answers found at {wins} of {len(BUDGETS)} budgets"
        if wins < len(BUDGETS)
        else "Same search model, more answers found at every budget"
    )
    frame(
        fig,
        t,
        2,
        head,
        f"LoCoMo held-out conversations 2-9, {N_Q:,} questions: share whose answer turns all "
        "reached the context",
        f"Source: bench/results/locomo/RESULTS.md, one run, no error bars. {REPO}",
    )
    ax = fig.add_axes((0.09, 0.17, 0.6, 0.62))
    style_ax(ax, t)
    xs = range(len(BUDGETS))
    series = [
        ("ContextMux, neural search", cm, t["blue"], "-", "o"),
        ("Plain vector, same model", vec, ORANGE, "-", "s"),
        ("ContextMux, hashing only", hsh, SKY, "--", "D"),
        ("Full history, cut at budget", full, GREY, ":", "^"),
    ]
    # Direct labels at the right end, pushed apart so they never overlap.
    order = sorted(range(len(series)), key=lambda i: -series[i][1][-1])
    pos: dict[int, float] = {}
    last = 2.0
    for i in order:
        y = min(series[i][1][-1], last - 0.065)
        pos[i] = y
        last = y
    for i, (label, ys, col, ls, mk) in enumerate(series):
        ax.plot(xs, ys, color=col, lw=2, ls=ls, marker=mk, ms=6, clip_on=False)
        ax.text(
            len(BUDGETS) - 1 + 0.15,
            pos[i],
            f"{label}  {f3(ys[-1])}",
            color=t["ink"],
            fontsize=9,
            va="center",
        )
    ax.set_xticks(list(xs), [f"{b // 1000}k" for b in BUDGETS])
    ax.set_xlabel("Context budget (tokens)", color=t["muted"], fontsize=9.5, labelpad=4)
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.grid(axis="y", color=t["line"], lw=0.5)
    ax.set_axisbelow(True)
    save(fig, "02-locomo-budgets", theme)
    ALT["02-locomo-budgets.png"] = (
        "Line chart of LoCoMo evidence recall against context budget (1k, 2k, 4k, 8k tokens). "
        f"ContextMux with neural search: {', '.join(map(f3, cm))}. Plain vector search with the "
        f"same model: {', '.join(map(f3, vec))}. ContextMux with hashing only: "
        f"{', '.join(map(f3, hsh))}. Full history cut at the budget: {', '.join(map(f3, full))}."
    )


def hbars(ax, t: dict, labels: list[str], vals: list[float], colors: list[str]) -> None:
    style_ax(ax, t)
    ys = list(range(len(vals)))[::-1]
    ax.barh(ys, vals, color=colors, height=0.6)
    for y, v in zip(ys, vals, strict=True):
        ax.text(v + 0.015, y, f3(v), va="center", fontsize=9, color=t["ink"])
    ax.set_yticks(ys, labels)
    ax.set_xlim(0, 1.12)
    ax.set_xticks([0, 0.5, 1.0])
    ax.tick_params(axis="y", length=0, labelsize=9.5, labelcolor=t["ink"])


def fig_versions(t: dict, theme: str) -> None:
    fig = plt.figure(figsize=(8, 5.2))
    tv = [tangle_recall(T_V1), tangle_recall(T_V2), tangle_recall(T_NOW)]
    lv = [
        recall(V1, "contextmux", 4000),
        recall(V2, "contextmux", 4000),
        recall(HASH, "contextmux", 4000),
        recall(NEU, "contextmux", 4000),
    ]
    frame(
        fig,
        t,
        3,
        f"LoCoMo at 4k tokens went from {f3(lv[0])} to {f3(lv[-1])} across versions",
        "Share of held-out questions whose answer reached the context; same 0-1 scale in "
        "both panels",
        f"Sources: bench/results (v0.1 at 18a5fcc, v0.2 at fbe9815), bench/results/locomo. {REPO}",
    )
    a1 = fig.add_axes((0.2, 0.14, 0.28, 0.6))
    a2 = fig.add_axes((0.68, 0.14, 0.28, 0.6))
    hbars(a1, t, ["v0.1", "v0.2", "v0.3"], tv, [GREY, SKY, t["blue"]])
    a1.set_title("TangleBench, 1k tokens", color=t["ink"], fontsize=10, loc="left")
    hbars(a2, t, ["v0.1", "v0.2", "v0.3 hash", "v0.3 neural"], lv, [GREY, SKY, SKY, t["blue"]])
    a2.set_title("LoCoMo, 4k tokens", color=t["ink"], fontsize=10, loc="left")
    save(fig, "03-versions", theme)
    ALT["03-versions.png"] = (
        "Two bar panels on the same 0 to 1 scale. TangleBench evidence recall at 1,000 tokens: "
        f"v0.1 {f3(tv[0])}, v0.2 {f3(tv[1])}, v0.3 {f3(tv[2])}. LoCoMo held-out evidence "
        f"recall at 4,000 tokens: v0.1 {f3(lv[0])}, v0.2 {f3(lv[1])}, v0.3 with hashing "
        f"{f3(lv[2])}, v0.3 with neural search {f3(lv[3])}."
    )


def fig_steps(t: dict, theme: str) -> None:
    rows = tuning_rows()
    keep = [
        ("v0.2 defaults", "v0.2 defaults (starting point)"),
        ("One ranked list, caps", "Cross cap 100, pool 300"),
        ("Compact lines", "Compact grouped lines (pool 200)"),
        ("Search model bge-small", "Search embedder bge-small (fastembed)"),
        ("Named-speaker boost", "Named-speaker boost 0.5 (no reranker)"),
        ("Neighbor turns", "Neighbor weight 0.6"),
        ("Search model bge-base", "Search embedder bge-base"),
        ("Larger caps", "Cross cap 400, pool 400 (4k / 8k)"),
    ]
    vals = []
    for _, key in keep:
        cell = next(
            c
            for ch, emb, c in rows
            if ch == key and (key != "Neighbor weight 0.6" or emb == "bge-small")
        )
        m = re.search(r"4k (\d\.\d+)", cell)
        vals.append(float(m.group(1)) if m else float(cell.split("/")[2]))
    labels = [k for k, _ in keep]
    big = max(range(1, len(vals)), key=lambda i: vals[i] - vals[i - 1])
    fig = plt.figure(figsize=(8, 5.6))
    frame(
        fig,
        t,
        4,
        f"The largest single step: {labels[big].lower()} (+{vals[big] - vals[big - 1]:.3f})",
        "LoCoMo dev conversations 0-1 (230 questions), recall at 4k tokens after each kept "
        "change, in order",
        f"Source: bench/results/TUNING.md (dev data, used for tuning). {REPO}",
    )
    ax = fig.add_axes((0.3, 0.12, 0.62, 0.66))
    cols = [GREY] + [t["blue"] if i == big else SKY for i in range(1, len(vals))]
    hbars(ax, t, labels, vals, cols)
    save(fig, "04-dev-steps", theme)
    ALT["04-dev-steps.png"] = (
        "Horizontal bars of LoCoMo dev recall at 4,000 tokens after each kept change: "
        + "; ".join(f"{lab} {f3(v)}" for lab, v in zip(labels, vals, strict=True))
        + f". The largest step is {labels[big].lower()}."
    )


def fig_types(t: dict, theme: str) -> None:
    types = ["single-hop", "temporal", "open-domain", "multi-hop"]
    cm = NEU["conditions"]["contextmux"]["4000"]["by_type"]
    vec = NEU["conditions"]["vector_rag"]["4000"]["by_type"]
    worst = min(types, key=lambda k: cm[k])
    fig = plt.figure(figsize=(8, 4.8))
    frame(
        fig,
        t,
        5,
        f"{worst.capitalize()} questions are still the weak spot ({f3(cm[worst])})",
        "LoCoMo held-out, 4k tokens. Square: plain vector search. Circle: ContextMux. Same model",
        f"Source: bench/results/locomo/summary-v0.3-bge-base-heldout-samples-2-9.json. {REPO}",
    )
    ax = fig.add_axes((0.24, 0.14, 0.56, 0.62))
    style_ax(ax, t)
    ys = list(range(len(types)))[::-1]
    for y, k in zip(ys, types, strict=True):
        ax.plot([vec[k], cm[k]], [y, y], color=t["line"], lw=2, zorder=1)
        ax.scatter([vec[k]], [y], color=ORANGE, marker="s", s=46, zorder=2)
        ax.scatter([cm[k]], [y], color=t["blue"], marker="o", s=52, zorder=3)
        ax.text(
            1.03,
            y,
            f"{f3(vec[k])} → {f3(cm[k])}",
            va="center",
            fontsize=9,
            color=t["ink"],
            transform=ax.get_yaxis_transform(),
        )
    ax.set_yticks(ys, [f"{k} (n={TYPE_N[k]})" for k in types])
    ax.tick_params(axis="y", length=0, labelcolor=t["ink"], labelsize=9.5)
    ax.set_xlim(0, 1)
    ax.grid(axis="x", color=t["line"], lw=0.5)
    ax.set_axisbelow(True)
    ax.set_ylim(-0.6, len(types) - 0.2)
    save(fig, "05-by-type", theme)
    ALT["05-by-type.png"] = (
        "Dot plot by LoCoMo question type at 4,000 tokens, plain vector search (square) to "
        "ContextMux (circle): " + "; ".join(f"{k} {f3(vec[k])} to {f3(cm[k])}" for k in types) + "."
    )


def box(ax, t: dict, x: float, y: float, w: float, h: float, title: str, body: str) -> None:
    from matplotlib.patches import FancyBboxPatch

    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.004,rounding_size=0.012",
            fc=t["panel"],
            ec=t["line"],
            lw=0.9,
        )
    )
    ax.text(x + 0.015, y + h - 0.035, title, color=t["ink"], fontsize=10.5, weight=600, va="top")
    ax.text(x + 0.015, y + h - 0.1, body, color=t["muted"], fontsize=8.6, va="top", linespacing=1.4)


def fig_pipeline(t: dict, theme: str) -> None:
    fig = plt.figure(figsize=(8, 4.6))
    frame(fig, t, 6, "How a message becomes a context", "One SQLite file; no API keys", f"{REPO}")
    ax = fig.add_axes((0.03, 0.1, 0.94, 0.68))
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    steps = [
        ("1  Route", "Pick a topic thread\nor start one; a\nnew person gets\ntheir own"),
        ("2  Card", "Title, owner, goal,\ndecisions, open\nquestions"),
        ("3  Search", "Keywords and\nvectors over each\nmessage with its\nthread and owner"),
        ("4  Score", "Neighbor turns\nshare a hit's score;\nthe named speaker\nranks higher"),
        ("5  Pack", "Pins, map, card,\nnewest turns, then\nhits by rank until\nthe budget is full"),
    ]
    w, gap = 0.165, 0.036
    for i, (title, body) in enumerate(steps):
        x = i * (w + gap) + 0.005
        box(ax, t, x, 0.42, w, 0.52, title, body)
        if i < len(steps) - 1:
            ax.annotate(
                "",
                xy=(x + w + gap - 0.004, 0.68),
                xytext=(x + w + 0.004, 0.68),
                arrowprops={"arrowstyle": "-|>", "color": t["muted"], "lw": 1},
            )
    ax.text(
        0.005,
        0.22,
        "Search model: bge-base-en-v1.5 through ONNX Runtime when the "
        "neural extra is installed,\nelse a built-in hashing embedder. Routing always uses "
        "the hashing embedder.",
        color=t["muted"],
        fontsize=8.6,
        va="top",
        linespacing=1.5,
    )
    save(fig, "06-pipeline", theme)
    ALT["06-pipeline.png"] = (
        "Five boxes in a row joined by arrows: Route (pick a topic thread), Card (title, owner, "
        "goal, decisions), Search (keywords and vectors over each message with its thread and "
        "owner), Score (neighbor turns share a hit's score, the named speaker ranks higher), "
        "Pack (pins, map, card, newest turns, then hits until the budget is full)."
    )


def hook_example() -> str:
    text = (ROOT / "README.md").read_text()
    start = text.index("[ContextMux] This prompt was filed under")
    return text[start : text.index("```", start)].rstrip()


def fig_context(t: dict, theme: str) -> None:
    ex = hook_example()
    lines = ex.splitlines()
    fig = plt.figure(figsize=(8, 1.75 + 0.19 * len(lines)))
    frame(
        fig,
        t,
        7,
        "What Claude Code receives with a prompt",
        "Real hook output after three prompts: two todo apps with different owners, then a trip",
        f"From README.md. {REPO}",
    )
    top = 1 - 1.2 / (1.75 + 0.19 * len(lines))
    ax = fig.add_axes((0.04, 0.1, 0.92, top - 0.1))
    ax.set_axis_off()
    from matplotlib.patches import FancyBboxPatch

    ax.add_patch(
        FancyBboxPatch(
            (0, 0),
            1,
            1,
            boxstyle="round,pad=0,rounding_size=0.01",
            fc=t["panel"],
            ec=t["line"],
            lw=0.9,
            transform=ax.transAxes,
        )
    )
    ax.text(
        0.02,
        0.97,
        ex,
        family="DejaVu Sans Mono",
        fontsize=7.6,
        color=t["ink"],
        va="top",
        linespacing=1.45,
        transform=ax.transAxes,
    )
    save(fig, "07-context", theme)
    ALT["07-context.png"] = (
        "Text block of the context ContextMux adds in Claude Code: the prompt was filed under a "
        "new thread T3 for a Montreal trip, a thread map listing T2 (Zayd's todo app, owner "
        "Zayd) and T1 (my todo app, owner user, latest decision: use SQLite), and the active "
        "card for T3."
    )


def hero(t: dict, theme: str, square: bool = False) -> None:
    fig = plt.figure(figsize=(8, 8) if square else (8, 4.2))
    fig.patch.set_facecolor(t["bg"])
    top = 0.9 if square else 0.86
    fig.text(0.06, top, "ContextMux", color=t["ink"], fontsize=30, weight=700, va="top")
    fig.text(
        0.06,
        top - (0.08 if square else 0.15),
        "Keeps long AI chats from mixing up topics.\nLocal, free, works with Claude Code "
        "and any model.",
        color=t["muted"],
        fontsize=13,
        va="top",
        linespacing=1.45,
    )
    stats = [
        (
            f3(recall(NEU, "contextmux", 4000)),
            f"LoCoMo, 4k tokens\nplain vector search: {f3(recall(NEU, 'vector_rag', 4000))}",
        ),
        (
            f3(recall(NEU, "contextmux", 8000)),
            f"LoCoMo, 8k tokens\nplain vector search: {f3(recall(NEU, 'vector_rag', 8000))}",
        ),
        (f3(tangle_recall(T_NOW)), "TangleBench, 1k tokens\nsynthetic, template-written"),
    ]
    for i, (num, lab) in enumerate(stats):
        if square:
            x, y = 0.06, 0.6 - i * 0.17
        else:
            x, y = 0.06 + i * 0.31, 0.42
        fig.text(x, y, num, color=t["blue"], fontsize=30 if square else 26, weight=700, va="top")
        fig.text(
            x,
            y - (0.075 if square else 0.13),
            lab,
            color=t["ink"],
            fontsize=10,
            va="top",
            linespacing=1.4,
        )
    fig.text(
        0.06,
        0.05,
        f"Share of held-out questions whose answer reached the context. One run each. {REPO}",
        color=t["muted"],
        fontsize=8.5,
    )
    name = "square-hero" if square else "01-hero"
    save(fig, name, theme)
    ALT[f"{name}.png"] = (
        "Title card for ContextMux, which keeps long AI chats from mixing up topics. Held-out "
        f"results: LoCoMo {f3(recall(NEU, 'contextmux', 4000))} at 4,000 tokens against "
        f"{f3(recall(NEU, 'vector_rag', 4000))} for plain vector search, "
        f"{f3(recall(NEU, 'contextmux', 8000))} at 8,000 tokens, and TangleBench "
        f"{f3(tangle_recall(T_NOW))} at 1,000 tokens."
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for theme, t in THEMES.items():
        hero(t, theme)
        hero(t, theme, square=True)
        fig_budgets(t, theme)
        fig_versions(t, theme)
        fig_steps(t, theme)
        fig_types(t, theme)
        fig_pipeline(t, theme)
        fig_context(t, theme)
    (OUT / "alt.json").write_text(json.dumps(ALT, indent=2) + "\n")
    print("\n".join(sorted(ALT)))


if __name__ == "__main__":
    main()
