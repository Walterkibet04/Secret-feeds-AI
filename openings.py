"""Three openings for the same story.

One request returns the news written three ways, each starting differently, so the editor
can pick the first line most likely to stop a reader. Why it matters: X tests a new post
from a small account on its first couple of hundred views and ranks it on likes per view
(home-mixer/scorers/author_cold_start.rs in xai-org/x-algorithm), and the first line is
what those viewers see.

This module only builds the prompt and reads the reply. The AI call itself stays in
generator.call_ai, untouched.
"""
import re

from generator import VOICE, _fill

# key, name shown on the page, name stored with the post in the posting log
LEADS = [
    ("figure", "Opens with the figure", "Lead: figure"),
    ("actor", "Opens with who", "Lead: who"),
    ("affected", "Opens with who it affects", "Lead: who it affects"),
]

OPENINGS_PROMPT = """You are helping create a post for Secret Feeds, a global news and geopolitics account on X.

""" + VOICE + """

YOUR JOB: write this news as three separate posts. Each one is complete on its own: one or two sentences, straight news, no question and no commentary. The facts are the same in all three. Only the way each post opens is different.

VERSION 1 opens with the most concrete detail in the source: a number, an amount, a date or a named place. If the source has no number, open with its most specific detail.
VERSION 2 opens with who did it or who said it (country + title + full name).
VERSION 3 opens with who or what it happens to, exactly as the source puts it. If the source doesn't say, open with where it happened.

RULES FOR ALL THREE:
- Rewrite the facts completely in your own words: different verbs and descriptive words, a different structure. X's duplicate check compares which words two posts share, not their order.
- Keep every fact, number, name and date exactly. Do not change the meaning. A claim stays a claim.
- If the source post contains someone's exact words in quotation marks, keep those words exactly in all three, with the attribution. Version 1 then opens with the quote, version 2 with who said it, version 3 with what the quote is about.
- After any flag emojis, no two versions start with the same word.
- Nothing that is not in the source. If the source is too thin for three different openings, still write three truthful ones, even if two end up close.
- Keep each post under 280 characters.

SOURCE POST (copied from X; everything between <<< and >>>, the markers are not quotation marks):
<<<
{tweet}
>>>

Reply in exactly this layout and nothing else:
---1---
(version 1)
---2---
(version 2)
---3---
(version 3)"""

_MARK = re.compile(r"^[ \t]*-{2,}[ \t]*([123])[ \t]*-{2,}[ \t]*$", re.M)
_FENCE = re.compile(r"^[ \t]*```\w*[ \t]*$", re.M)
_LABEL = re.compile(r"^\s*(?:\(?version\s*[123]\)?|post\s*[123])\s*[:.\-]?\s*", re.I)


def build_prompt(tweet: str) -> str:
    return _fill(OPENINGS_PROMPT, tweet, tweet=tweet)


def parse(reply: str) -> list[tuple[str, str, str, str]]:
    """Split the reply into its versions: (key, page label, log label, text) for each one found.

    A version the model left out, or left as the "(version 1)" placeholder, is skipped."""
    parts = _MARK.split(_FENCE.sub("", reply or ""))
    found: dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        text = _LABEL.sub("", parts[i + 1].strip()).strip()
        if text and parts[i] not in found:
            found[parts[i]] = text
    out = []
    for n, (key, label, log_label) in enumerate(LEADS, 1):
        text = found.get(str(n), "")
        if text:
            out.append((key, label, log_label, text))
    return out
