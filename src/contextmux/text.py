"""Small, dependency-free text helpers: tokens, token estimates, entities, owners, cues."""

from __future__ import annotations

import re
from collections import Counter

STOPWORDS = frozenset(
    [
        "a",
        "about",
        "above",
        "after",
        "again",
        "against",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "done",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "get",
        "got",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "let",
        "lets",
        "me",
        "more",
        "most",
        "my",
        "myself",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "ourselves",
        "out",
        "over",
        "own",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "themselves",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
        "yourself",
        "yourselves",
        "ok",
        "okay",
        "yes",
        "yeah",
        "sure",
        "please",
        "thanks",
        "thank",
        "hi",
        "hello",
        "hey",
        "also",
        "like",
        "really",
        "want",
        "need",
        "make",
        "use",
        "using",
        "used",
        "one",
        "two",
        "new",
        "way",
        "thing",
        "things",
        "something",
        "anything",
        "still",
        "going",
        "gonna",
        "know",
        "think",
        "see",
        "look",
        "well",
        "right",
        "much",
        "many",
        "maybe",
        "actually",
        "back",
        "first",
        "last",
        "next",
    ]
)

# Capitalised words that start sentences or are pronoun-like and must never be an owner/entity.
NOT_NAMES = frozenset(
    [
        "I",
        "Im",
        "Ive",
        "Id",
        "It",
        "Its",
        "Let",
        "Lets",
        "That",
        "Thats",
        "This",
        "There",
        "Theres",
        "What",
        "Whats",
        "Where",
        "Who",
        "Whos",
        "How",
        "Hows",
        "The",
        "A",
        "An",
        "And",
        "But",
        "Or",
        "So",
        "If",
        "When",
        "Then",
        "Also",
        "Yes",
        "No",
        "Ok",
        "Okay",
        "Sure",
        "Please",
        "Thanks",
        "Hi",
        "Hello",
        "Hey",
        "My",
        "Our",
        "Your",
        "We",
        "You",
        "They",
        "He",
        "She",
        "Can",
        "Could",
        "Should",
        "Would",
        "Will",
        "Do",
        "Does",
        "Did",
        "Is",
        "Are",
        "Was",
        "Were",
        "Now",
        "Here",
        "Today",
        "Tomorrow",
        "Yesterday",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
        "Just",
        "Maybe",
        "Next",
        "First",
        "Last",
        "Actually",
        "Back",
        "Great",
        "Nice",
        "Cool",
        "Good",
        "Fine",
        "Done",
        "Use",
        "Make",
        "Add",
        "Fix",
        "Write",
        "Run",
        "Show",
        "Tell",
        "Give",
        "Keep",
        "Change",
        "Remove",
        "Update",
        "Check",
        "Try",
        "Help",
        "Please",
        "Why",
        "Which",
        "Whose",
        "Everyone",
        "Remember",
        "Note",
        "Pin",
        "Close",
        "Open",
        "Recall",
        "Same",
        "Another",
        "Other",
    ]
)

_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-\.']*[A-Za-z0-9]|[A-Za-z0-9]")
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def estimate_tokens(text: str) -> int:
    """Rough token count (about four characters per token), good enough for budgeting."""
    return max(1, (len(text) + 3) // 4)


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def stem(word: str) -> str:
    """Very light suffix stripping so 'projects' and 'project' match."""
    w = word.lower().strip(".'")
    if w.endswith("'s"):
        w = w[:-2]
    for suf in ("ings", "ing", "ies", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def content_tokens(text: str) -> list[str]:
    """Lowercased, stemmed tokens with stopwords removed."""
    out = []
    for w in words(text):
        lw = w.lower().strip(".'")
        if lw.endswith("'s"):
            lw = lw[:-2]
        if lw in STOPWORDS or len(lw) < 2:
            continue
        out.append(stem(lw))
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s and s.strip()]


def first_sentence(text: str, limit: int = 80) -> str:
    sents = sentences(text)
    s = sents[0] if sents else text.strip()
    s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


# "Zayd's todo app", "Priya's essay": a possessive name followed (within two words) by a
# project-like noun. "Python's GIL" or "React's hooks" do not count as owners.
PROJECT_NOUNS = (
    "app|apps|project|projects|code|repo|essay|paper|thesis|report|game|trip|garden|robot|"
    "arm|model|classifier|site|website|startup|business|homework|plan|idea|budget|"
    "spreadsheet|bot|script|library|package|tool|team|class|lab|book|story|resume|cv|"
    "application|portfolio|band|setlist|recipe|build|server|pipeline|dataset|thing|work"
)
_POSSESSIVE = re.compile(
    r"\b([A-Z][a-z]{1,20})['’]s\s+(?:[\w-]+\s+){0,2}?(?:" + PROJECT_NOUNS + r")\b"
)
_FOR_NAME = re.compile(r"\b(?:helping|help)\s+([A-Z][a-z]{1,20})\s+(?:with|on|plan|build)\b")
_NAME_DOING = re.compile(
    r"\b([A-Z][a-z]{1,20})\s+(?:is|was|has been|wants to|needs to)\s+"
    r"(?:building|making|writing|working on|doing|planning|training|running|using)\b"
)
_MY_FRIEND = re.compile(
    r"\bmy\s+(?:friend|brother|sister|mom|dad|teammate|classmate|cousin|boss|coworker)\s+"
    r"([A-Z][a-z]{1,20})\b"
)
_FIRST_PERSON = re.compile(r"\b(?:my|mine|i'm|i am|i'm building|our)\b", re.IGNORECASE)


def _ok_name(name: str) -> bool:
    return name not in NOT_NAMES and name.lower() not in STOPWORDS


def explicit_owner(text: str) -> str | None:
    """Return a person named as the owner of the topic ("Zayd's app", "my friend Zayd"), if any."""
    for pattern in (_MY_FRIEND, _POSSESSIVE, _NAME_DOING, _FOR_NAME):
        for m in pattern.finditer(text):
            name = m.group(1)
            if _ok_name(name):
                return name
    return None


def mentions_self(text: str) -> bool:
    return bool(_FIRST_PERSON.search(text))


_CODEISH = re.compile(
    r"`([^`]{2,40})`|\b([\w\-]+\.(?:py|js|ts|tsx|rs|go|md|json|toml|yaml|yml|sql|c|cpp|h|java|rb|sh))\b"
)
_CAPWORD = re.compile(r"\b([A-Z][a-zA-Z0-9]+(?:[A-Z][a-zA-Z0-9]+)*|[A-Z]{2,}[0-9]*)\b")


def extract_entities(text: str, limit: int = 12) -> list[str]:
    """Names, products and identifiers mentioned in the text (heuristic, no model)."""
    found: Counter[str] = Counter()
    for m in _CODEISH.finditer(text):
        found[(m.group(1) or m.group(2)).strip()] += 2
    for sent in sentences(text):
        for i, m in enumerate(_CAPWORD.finditer(sent)):
            w = m.group(1)
            if not _ok_name(w):
                continue
            # The first word of a sentence is only an entity if it looks like a proper noun
            # elsewhere too, or is CamelCase / an acronym.
            if i == 0 and m.start() == 0 and w[1:].islower():
                continue
            found[w] += 1
    return [w for w, _ in found.most_common(limit)]


_DECISION = re.compile(
    r"\b(?:decided|decide to|we'?ll use|we will use|let'?s use|let'?s go with|going with|"
    r"go with|settled on|chose|choose|picked|switch(?:ed)? to|instead of|the plan is|"
    r"we agreed|agreed to|final answer is|stick with|use \w+ for|"
    r"let'?s (?:make|do|pick|keep|build|book|take|cap|set|finish)|we'?ll (?:go|make|do|keep))\b",
    re.IGNORECASE,
)
_ASKS_DECISION = re.compile(
    r"\b(?:decide|decided|decision|decisions|agree|agreed|settle|settled|choose|chose|chosen|"
    r"pick|picked|went with|go with|going with|plan(?:ned)? (?:was|is)|what (?:did|do) we use)\b",
    re.IGNORECASE,
)
_DONE = re.compile(
    r"\b(?:that'?s all|we'?re done|all done|done with (?:this|that)|close (?:this|the) thread|"
    r"finished (?:this|that|the)|wrap(?:ping)? up)\b",
    re.IGNORECASE,
)
_GOAL = re.compile(
    r"\b(?:i want to|i need to|we need to|goal is|trying to|help me|can you|i'?m building|"
    r"build|write|fix|plan|design|create|set up|make)\b",
    re.IGNORECASE,
)


def decision_sentences(text: str) -> list[str]:
    return [first_sentence(s, 160) for s in sentences(text) if _DECISION.search(s)]


def is_decision(text: str) -> bool:
    """True if the text states a decision ("let's use X", "we settled on Y")."""
    return bool(_DECISION.search(text))


def asks_decision(text: str) -> bool:
    """True if the text asks about a decision ("what did we decide about ...")."""
    return bool(_ASKS_DECISION.search(text))


def question_sentences(text: str) -> list[str]:
    return [first_sentence(s, 160) for s in sentences(text) if s.rstrip().endswith("?")]


def goal_sentence(text: str) -> str:
    for s in sentences(text):
        if _GOAL.search(s):
            return first_sentence(s, 140)
    return first_sentence(text, 140)


def says_done(text: str) -> bool:
    return bool(_DONE.search(text))


_SHIFT = re.compile(
    r"\b(?:separately|unrelated|different (?:topic|question|thing)|new topic|"
    r"another (?:thing|topic|question)|"
    r"switching gears|change of topic|on another note|by the way|btw|totally different)\b",
    re.IGNORECASE,
)
_RETURN = re.compile(
    r"\b(?:back to|returning to|going back to|about the|regarding|re:)\b", re.IGNORECASE
)


def topic_shift(text: str) -> bool:
    """The user signals a new topic ("separately", "on another note")."""
    return bool(_SHIFT.search(text))


def topic_return(text: str) -> bool:
    """The user signals a return to an earlier topic ("back to the router")."""
    return bool(_RETURN.search(text))


def message_owner(text: str, speaker: str) -> str | None:
    """Who the message is about: a named person, the speaker ("my app"), or unknown."""
    named = explicit_owner(text)
    if named is not None:
        return named
    return speaker if mentions_self(text) else None


FOLLOW_UP_WORDS = frozenset(
    [
        "say",
        "more",
        "example",
        "give",
        "continue",
        "sound",
        "good",
        "sense",
        "wait",
        "next",
        "go",
        "ahead",
        "proceed",
        "explain",
        "elaborate",
        "expand",
        "detail",
        "details",
        "step",
        "steps",
        "again",
        "fine",
        "great",
        "perfect",
        "agree",
        "try",
        "do",
        "done",
        "keep",
        "same",
        "that",
        "this",
        "it",
        "why",
        "how",
        "what",
    ]
)


def is_low_content(text: str) -> bool:
    """Short follow-ups like "yes do that" or "can you give an example?" that continue the
    last topic. Anything naming a thing, a person or a topic word is not low content."""
    toks = [t for t in content_tokens(text) if t not in FOLLOW_UP_WORDS]
    return not toks and not extract_entities(text) and explicit_owner(text) is None


def fts_query(text: str, max_terms: int = 12) -> str:
    """Turn free text into a safe FTS5 OR query."""
    terms = []
    seen = set()
    for w in words(text):
        lw = w.lower().strip(".'")
        if lw.endswith("'s"):
            lw = lw[:-2]
        lw = re.sub(r"[^a-z0-9]", "", lw)
        if len(lw) < 2 or lw in STOPWORDS or lw in seen:
            continue
        seen.add(lw)
        terms.append(f'"{lw}"*' if len(lw) > 3 else f'"{lw}"')
        if len(terms) >= max_terms:
            break
    return " OR ".join(terms)
