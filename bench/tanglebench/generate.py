"""TangleBench generator: long chats that weave 3 to 8 topics together.

Every message gets a stable id (M-0001 ...). Ground truth (true topic and owner per message)
and the questions are written to separate files from the conversation itself.

Hard cases built in:
- two similar projects (same kind) owned by different people, with different choices
- a topic that comes back after a long gap
- an important first message that is asked about at the end
- enough length that plain truncation must drop early messages
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

SPEAKER = "Sam"
FRIENDS = ["Priya", "Diego", "Mei", "Omar", "Lena", "Kofi", "Ana", "Tariq", "Noah", "Ines"]

# kind -> noun, opener, slots (label, values, fact template, decision template), asks
KINDS: dict[str, dict] = {
    "webapp": {
        "noun": "todo app",
        "opener": "{Ref} building a todo app for {purpose} and I want help planning it.",
        "purpose": ["school clubs", "a small team", "personal use", "a robotics team"],
        "slots": [
            (
                "database",
                ["SQLite", "Postgres", "MongoDB", "MySQL"],
                "{ref_cap} todo app stores everything in {v}.",
                "For {ref} todo app, let's use {v} as the database.",
            ),
            (
                "web framework",
                ["FastAPI", "Django", "Flask", "Express"],
                "The backend of {ref} todo app is written with {v}.",
                "We decided {ref} todo app will use {v} for the backend.",
            ),
            (
                "login method",
                ["session cookies", "JWT tokens", "magic email links", "GitHub OAuth"],
                "Users of {ref} todo app sign in with {v}.",
                "Let's go with {v} for login in {ref} todo app.",
            ),
            (
                "hosting",
                ["a Raspberry Pi", "Fly.io", "Render", "a school server"],
                "{ref_cap} todo app will be hosted on {v}.",
                "We settled on {v} to host {ref} todo app.",
            ),
        ],
        "asks": [
            "How should I structure the folders for the todo app?",
            "What tables does a todo app need for tasks and tags?",
            "How do I add due-date reminders to the todo app?",
            "Should the todo app have an API first or pages first?",
        ],
    },
    "trip": {
        "noun": "trip",
        "opener": "{Ref} planning a trip to {purpose} and need help with the plan.",
        "purpose": ["Montreal", "Chicago", "Washington DC", "Boston"],
        "slots": [
            (
                "month",
                ["March", "June", "August", "October"],
                "{ref_cap} trip is happening in {v}.",
                "We decided the trip for {ref_obj} will be in {v}.",
            ),
            (
                "transport",
                ["the train", "a rental car", "an overnight bus", "a flight"],
                "For {ref} trip the plan is to travel by {v}.",
                "Let's go with {v} to get there for {ref} trip.",
            ),
            (
                "hotel area",
                ["the old town", "near the university", "by the river", "downtown"],
                "{ref_cap} trip hotel should be {v}.",
                "We settled on a hotel {v} for {ref} trip.",
            ),
            (
                "budget",
                ["600 dollars", "900 dollars", "1200 dollars", "400 dollars"],
                "The whole budget for {ref} trip is {v}.",
                "We agreed to cap {ref} trip at {v}.",
            ),
        ],
        "asks": [
            "What museums are worth it on this trip?",
            "How many days is enough for the trip?",
            "What should I pack for the trip?",
            "Is it cheaper to book the trip hotel early?",
        ],
    },
    "mlmodel": {
        "noun": "image classifier",
        "opener": "{Ref} training an image classifier for {purpose}.",
        "purpose": ["plant diseases", "bird species", "recycling sorting", "handwritten digits"],
        "slots": [
            (
                "dataset",
                [
                    "a Kaggle dataset",
                    "photos we took ourselves",
                    "CIFAR-10",
                    "a Hugging Face dataset",
                ],
                "{ref_cap} image classifier is trained on {v}.",
                "We decided to train {ref} image classifier on {v}.",
            ),
            (
                "model",
                ["ResNet-18", "a small CNN", "MobileNetV3", "a ViT-Tiny"],
                "The image classifier for {ref_obj} uses {v}.",
                "Let's use {v} as the model for {ref} image classifier.",
            ),
            (
                "optimizer",
                ["AdamW", "SGD with momentum", "Adam", "Lion"],
                "{ref_cap} image classifier trains with {v}.",
                "We settled on {v} as the optimizer for {ref} image classifier.",
            ),
            (
                "epochs",
                ["10 epochs", "30 epochs", "50 epochs", "5 epochs"],
                "Training {ref} image classifier runs for {v}.",
                "We agreed to train {ref} image classifier for {v}.",
            ),
        ],
        "asks": [
            "How do I stop the image classifier from overfitting?",
            "What learning rate should the classifier start with?",
            "How do I plot the classifier's confusion matrix?",
            "Should I use data augmentation for the classifier?",
        ],
    },
    "garden": {
        "noun": "garden",
        "opener": "{Ref} starting a vegetable garden in {purpose} this year.",
        "purpose": ["the backyard", "a community plot", "raised beds", "containers on a deck"],
        "slots": [
            (
                "main crop",
                ["tomatoes", "peppers", "zucchini", "beans"],
                "The main crop in {ref} garden is {v}.",
                "We decided {ref} garden will mostly grow {v}.",
            ),
            (
                "watering",
                ["drip irrigation", "a soaker hose", "hand watering", "a timer sprinkler"],
                "{ref_cap} garden gets watered with {v}.",
                "Let's go with {v} for watering {ref} garden.",
            ),
            (
                "soil",
                ["compost mix", "bagged raised-bed soil", "clay with amendments", "peat-free mix"],
                "{ref_cap} garden soil is {v}.",
                "We settled on {v} as the soil for {ref} garden.",
            ),
            (
                "bed size",
                ["4 by 8 feet", "3 by 6 feet", "10 by 10 feet", "2 by 4 feet"],
                "Each bed in {ref} garden is {v}.",
                "We agreed the beds in {ref} garden will be {v}.",
            ),
        ],
        "asks": [
            "When should I plant seedlings in the garden?",
            "How do I keep rabbits out of the garden?",
            "Which companion plants help the garden?",
            "How much sun does the garden need?",
        ],
    },
    "robot": {
        "noun": "robot arm",
        "opener": "{Ref} building a small robot arm for {purpose}.",
        "purpose": ["a science fair", "sorting LEGO bricks", "drawing pictures", "a class demo"],
        "slots": [
            (
                "controller",
                ["an Arduino Uno", "an ESP32", "a Raspberry Pi Pico", "a Raspberry Pi 4"],
                "{ref_cap} robot arm is controlled by {v}.",
                "We decided {ref} robot arm will run on {v}.",
            ),
            (
                "motors",
                ["SG90 servos", "MG996R servos", "NEMA 17 steppers", "28BYJ-48 steppers"],
                "The joints of {ref} robot arm use {v}.",
                "Let's use {v} for the joints of {ref} robot arm.",
            ),
            (
                "language",
                ["MicroPython", "C++", "CircuitPython", "Rust"],
                "The firmware for {ref} robot arm is written in {v}.",
                "We settled on {v} for the robot arm firmware for {ref_obj}.",
            ),
            (
                "power",
                ["a 6V battery pack", "a 5V 3A adapter", "a bench power supply", "USB power"],
                "{ref_cap} robot arm is powered by {v}.",
                "We agreed {ref} robot arm will use {v} for power.",
            ),
        ],
        "asks": [
            "How do I calibrate the robot arm joints?",
            "What inverse kinematics math does the robot arm need?",
            "How do I stop the robot arm from jittering?",
            "How should the robot arm gripper be designed?",
        ],
    },
    "essay": {
        "noun": "college essay",
        "opener": "{Ref} writing a college essay for {purpose}.",
        "purpose": [
            "the Common App",
            "a scholarship",
            "an engineering program",
            "an honors college",
        ],
        "slots": [
            (
                "topic",
                [
                    "moving countries",
                    "building a robot",
                    "working at a bakery",
                    "learning piano late",
                ],
                "{ref_cap} college essay is about {v}.",
                "We decided {ref} college essay will focus on {v}.",
            ),
            (
                "word limit",
                ["650 words", "500 words", "250 words", "400 words"],
                "The college essay for {ref_obj} has a limit of {v}.",
                "We agreed to keep {ref} college essay under {v}.",
            ),
            (
                "opening",
                ["a dialogue line", "a vivid scene", "a surprising fact", "a short question"],
                "{ref_cap} college essay opens with {v}.",
                "Let's open {ref} college essay with {v}.",
            ),
            (
                "deadline",
                ["November 1", "January 5", "December 15", "February 1"],
                "{ref_cap} college essay is due {v}.",
                "We settled on finishing {ref} college essay by {v}.",
            ),
        ],
        "asks": [
            "How do I make the college essay sound less generic?",
            "Should the college essay mention grades at all?",
            "How do I end the college essay strongly?",
            "Who should proofread the college essay?",
        ],
    },
    "game": {
        "noun": "game",
        "opener": "{Ref} making a small video game for {purpose}.",
        "purpose": ["a game jam", "a class project", "friends to play", "a portfolio"],
        "slots": [
            (
                "engine",
                ["Godot", "Pygame", "LOVE2D", "Bevy"],
                "{ref_cap} game is built in {v}.",
                "We decided {ref} game will be made with {v}.",
            ),
            (
                "genre",
                ["a platformer", "a puzzle game", "a roguelike", "a racing game"],
                "{ref_cap} game is {v}.",
                "Let's make {ref} game {v}.",
            ),
            (
                "art style",
                ["pixel art", "low-poly 3D", "hand-drawn sprites", "simple vector shapes"],
                "The art in {ref} game is {v}.",
                "We settled on {v} for the art of {ref} game.",
            ),
            (
                "save system",
                ["JSON files", "SQLite", "player prefs", "no saves at all"],
                "{ref_cap} game saves progress with {v}.",
                "We agreed {ref} game will save progress with {v}.",
            ),
        ],
        "asks": [
            "How do I make the game controls feel tight?",
            "How many levels should the game have?",
            "What is a good difficulty curve for the game?",
            "How do I add sound effects to the game?",
        ],
    },
    "budget": {
        "noun": "budget spreadsheet",
        "opener": "{Ref} setting up a budget spreadsheet for {purpose}.",
        "purpose": ["a summer job", "a club treasury", "college savings", "a family"],
        "slots": [
            (
                "tool",
                ["LibreOffice Calc", "Google Sheets", "a CSV and Python", "Excel Online"],
                "{ref_cap} budget spreadsheet lives in {v}.",
                "We decided {ref} budget spreadsheet will use {v}.",
            ),
            (
                "monthly limit",
                ["300 dollars", "1500 dollars", "80 dollars", "2500 dollars"],
                "The monthly limit in {ref} budget spreadsheet is {v}.",
                "We agreed the monthly limit for {ref} budget spreadsheet is {v}.",
            ),
            (
                "categories",
                [
                    "five categories",
                    "needs, wants and savings",
                    "ten categories",
                    "fixed and flexible costs",
                ],
                "{ref_cap} budget spreadsheet is split into {v}.",
                "Let's split {ref} budget spreadsheet into {v}.",
            ),
            (
                "savings goal",
                ["20 percent", "10 percent", "a laptop fund", "an emergency fund"],
                "The savings goal in {ref} budget spreadsheet is {v}.",
                "We settled on {v} as the savings goal for {ref} budget spreadsheet.",
            ),
        ],
        "asks": [
            "How do I add a chart to the budget spreadsheet?",
            "What formula sums each category in the budget spreadsheet?",
            "How do I track subscriptions in the budget spreadsheet?",
            "Should the budget spreadsheet track cash separately?",
        ],
    },
}

GENERIC_ASKS = [
    "What is a common mistake people make with a {noun}?",
    "How long should the {noun} take to finish?",
    "What should I do first for the {noun}?",
    "Can you make a short checklist for the {noun}?",
    "What would make the {noun} better?",
    "How do I keep the {noun} organized?",
    "Is there a cheaper way to do the {noun}?",
    "What should I double check on the {noun}?",
    "Who could give feedback on the {noun}?",
    "What is the riskiest part of the {noun}?",
    "How do I track progress on the {noun}?",
    "What can I skip on the {noun} if time runs out?",
]
FOLLOW_UPS = [
    "ok, what next?",
    "can you say more about that?",
    "yes, do that",
    "sounds good, continue",
    "wait, why?",
    "and after that?",
    "makes sense",
    "can you give an example?",
]
ACKS = [
    "Got it. {s}",
    "Noted: {s}",
    "Okay, keeping that in mind. {s}",
    "Understood. {s}",
    "Sure. Here is how I would approach it: {s}",
]
GENERIC_REPLIES = [
    "Here is a short plan: start small, test each step, then build on it.",
    "A good first step is to write down the requirements and check them as you go.",
    "I would split this into three parts and do the riskiest part first.",
    "That depends on your constraints, but the simplest option is usually best.",
]


@dataclass
class Topic:
    tid: str
    kind: str
    owner: str
    values: dict[str, str]
    decision_slots: list[str]
    purpose: str
    script: list[tuple[str, str | None]] = field(default_factory=list)  # (text, slot)


def _refs(owner: str) -> dict[str, str]:
    if owner == SPEAKER:
        return {"ref": "my", "ref_cap": "My", "ref_obj": "me", "Ref": "I'm"}
    return {
        "ref": f"{owner}'s",
        "ref_cap": f"{owner}'s",
        "ref_obj": owner,
        "Ref": f"My friend {owner} is",
    }


def make_topics(rng: random.Random, n_topics: int) -> list[Topic]:
    kinds = rng.sample(list(KINDS), n_topics - 1)
    kinds.append(kinds[0])  # the similar-project trap: same kind, different owner
    friends = rng.sample(FRIENDS, n_topics)
    topics: list[Topic] = []
    for i, kind in enumerate(kinds):
        spec = KINDS[kind]
        if i == 0:
            owner = SPEAKER
        elif i == len(kinds) - 1:
            owner = friends[0]  # owner of the twin project
        else:
            owner = SPEAKER if rng.random() < 0.4 else friends[i]
        values = {}
        for label, options, _, _ in spec["slots"]:
            taken = {t.values.get(label) for t in topics if t.kind == kind}
            values[label] = rng.choice([o for o in options if o not in taken])
        labels = [s[0] for s in spec["slots"]]
        decision_slots = rng.sample(labels, 2)
        topics.append(
            Topic(f"T{i + 1}", kind, owner, values, decision_slots, rng.choice(spec["purpose"]))
        )
    for t in topics:
        _script(rng, t)
    return topics


def _script(rng: random.Random, t: Topic) -> None:
    spec = KINDS[t.kind]
    r = _refs(t.owner)
    t.script.append((spec["opener"].format(purpose=t.purpose, **r), None))
    body: list[tuple[str, str | None]] = []
    for label, _, fact_tpl, dec_tpl in spec["slots"]:
        tpl = dec_tpl if label in t.decision_slots else fact_tpl
        body.append((tpl.format(v=t.values[label], **r), label))
    for ask in rng.sample(spec["asks"], 2):
        body.append((ask, None))
    rng.shuffle(body)
    for text, slot in body:
        t.script.append((text, slot))
        if rng.random() < 0.35:
            t.script.append((rng.choice(FOLLOW_UPS), None))


def weave(rng: random.Random, topics: list[Topic], min_msgs: int) -> list[dict]:
    """Interleave topic scripts in short runs; hold one topic back for a long-gap return."""
    queues = {t.tid: list(t.script) for t in topics}
    returning = topics[1].tid if len(topics) > 2 else None
    held: list[tuple[str, str | None]] = []
    if returning:
        held = queues[returning][-3:]
        queues[returning] = queues[returning][:-3]

    by_id = {t.tid: t for t in topics}
    order: list[tuple[str, str, str | None]] = []  # (topic, text, slot)
    first = topics[0].tid
    order.append((first, queues[first].pop(0)[0], None))
    last = first
    while any(queues.values()):
        live = [k for k, q in queues.items() if q and k != last] or [
            k for k, q in queues.items() if q
        ]
        tid = rng.choice(live)
        run = rng.randint(2, 4)
        for i in range(run):
            if not queues[tid]:
                break
            text, slot = queues[tid].pop(0)
            if i == 0 and order and text in FOLLOW_UPS:
                text = _switch_line(rng, by_id[tid])
            order.append((tid, text, slot))
        last = tid
    if returning and held:
        t = by_id[returning]
        for i, (text, slot) in enumerate(held):
            if i == 0 and text in FOLLOW_UPS:
                text = _switch_line(rng, t)
            elif i == 0:
                text = (
                    "Back to " + _refs(t.owner)["ref"] + " " + KINDS[t.kind]["noun"] + ": " + text
                )
            order.append((returning, text, slot))

    # Pad with extra generic asks so plain truncation must drop early messages. Each one is
    # placed right after a message of its own topic, as a person would ask it.
    while len(order) * 2 < min_msgs:
        i = rng.randint(1, len(order) - 4)
        tid = order[i][0]
        noun = KINDS[by_id[tid].kind]["noun"]
        order.insert(i + 1, (tid, rng.choice(GENERIC_ASKS).format(noun=noun), None))

    msgs: list[dict] = []
    ts = 1_700_000_000.0
    gap_at = len(order) - len(held) if held else None
    for i, (tid, text, slot) in enumerate(order):
        if gap_at is not None and i == gap_at:
            ts += 3 * 3600  # the long gap before the returning topic
        ts += 60
        msgs.append(
            {
                "role": "user",
                "speaker": SPEAKER,
                "text": text,
                "topic": tid,
                "owner": by_id[tid].owner,
                "slot": slot,
                "ts": ts,
            }
        )
        ts += 30
        reply = rng.choice(ACKS).format(s=text) if slot else rng.choice(GENERIC_REPLIES)
        msgs.append(
            {
                "role": "assistant",
                "speaker": "assistant",
                "text": reply,
                "topic": tid,
                "owner": by_id[tid].owner,
                "slot": None,
                "ts": ts,
            }
        )
    for i, m in enumerate(msgs):
        m["mid"] = f"M-{i + 1:04d}"
    return msgs


def _switch_line(rng: random.Random, t: Topic) -> str:
    r = _refs(t.owner)
    noun = KINDS[t.kind]["noun"]
    return rng.choice(
        [
            f"Back to {r['ref']} {noun}: what should I do next?",
            f"About {r['ref']} {noun} again, what is the next step?",
            f"Switching to {r['ref']} {noun}. Where were we?",
        ]
    )


def questions(topics: list[Topic], msgs: list[dict]) -> list[dict]:
    """Questions asked after the conversation, each with the message ids that answer it."""

    def mid_for(tid: str, slot: str) -> str:
        return next(
            m["mid"]
            for m in msgs
            if m["topic"] == tid and m["slot"] == slot and m["role"] == "user"
        )

    qs: list[dict] = [
        {
            "qid": "Q-first",
            "type": "first_request",
            "topic": topics[0].tid,
            "owner": topics[0].owner,
            "text": "What was my very first request in this chat?",
            "gold_mids": [msgs[0]["mid"]],
            "answer": msgs[0]["text"],
        }
    ]
    for t in topics:
        r = _refs(t.owner)
        noun = KINDS[t.kind]["noun"]
        slot = t.decision_slots[0]
        qs.append(
            {
                "qid": f"Q-{t.tid}-decision",
                "type": "decision",
                "topic": t.tid,
                "owner": t.owner,
                "text": f"What did we decide about the {slot} for {r['ref']} {noun}?",
                "gold_mids": [mid_for(t.tid, slot)],
                "answer": t.values[slot],
            }
        )
    a, b = topics[0], topics[-1]  # the twin projects
    noun = KINDS[a.kind]["noun"]
    for t in (a, b):
        slot = KINDS[t.kind]["slots"][0][0]
        qs.append(
            {
                "qid": f"Q-{t.tid}-owner",
                "type": "owner",
                "topic": t.tid,
                "owner": t.owner,
                "text": f"Whose {noun} has {t.values[slot]} as the {slot}?",
                "gold_mids": [mid_for(t.tid, slot)],
                "answer": t.owner,
            }
        )
    return qs


def generate(seed: int, min_msgs: int = 240) -> dict:
    rng = random.Random(seed)
    n_topics = rng.randint(3, 8)
    topics = make_topics(rng, n_topics)
    msgs = weave(rng, topics, min_msgs)
    return {
        "conversation": [{k: m[k] for k in ("mid", "role", "speaker", "text", "ts")} for m in msgs],
        "labels": [
            {"mid": m["mid"], "topic": m["topic"], "owner": m["owner"], "slot": m["slot"]}
            for m in msgs
        ],
        "topics": [
            {
                "topic": t.tid,
                "kind": t.kind,
                "owner": t.owner,
                "values": t.values,
                "decision_slots": t.decision_slots,
            }
            for t in topics
        ],
        "questions": questions(topics, msgs),
        "seed": seed,
    }


def write(out: Path, seeds: list[int], min_msgs: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for seed in seeds:
        data = generate(seed, min_msgs)
        base = out / f"seed-{seed:03d}"
        base.mkdir(exist_ok=True)
        for key in ("conversation", "labels", "questions", "topics"):
            (base / f"{key}.json").write_text(json.dumps(data[key], indent=1))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Generate TangleBench conversations")
    ap.add_argument("--out", type=Path, default=Path("bench/data"))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(10)))
    ap.add_argument("--min-messages", type=int, default=240)
    args = ap.parse_args()
    write(args.out, args.seeds, args.min_messages)
    print(f"wrote {len(args.seeds)} conversations to {args.out}")
