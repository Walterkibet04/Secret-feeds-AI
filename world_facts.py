"""Current heads of state and government for every country.

The AI models' training data is old, so they get titles wrong ("former President
Trump"). This module keeps a list of who holds each country's top offices today and
hands the prompt only the countries a story mentions (by name, demonym, capital, flag
emoji or leader's surname), so the prompt stays short.

The names come from Wikipedia's "List of current heads of state and government": one
small page, locked against casual edits and normally updated within hours of a change
of leader. The tool reads it again every six hours. (The first version asked Wikidata.
Checked against this page and news reports in December 2026, Wikidata still named
predecessors in Iraq, Vietnam, Laos and elsewhere, so it was dropped.)

If the page can't be reached, the tool keeps working: it uses the last download saved
on this machine, or the copy shipped with the code (world_leaders_seed.json), and
current_facts.txt still applies. Open /facts on the site to see which copy is in use
and why the last download failed.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

CACHE_FILE = Path(__file__).with_name("world_leaders.json")
# A copy shipped with the code, so there is data from the first request after every
# restart (hosts like Render wipe saved files when the app restarts). It also holds the
# facts that don't change with governments: country codes, demonyms and capitals.
SEED_FILE = Path(__file__).with_name("world_leaders_seed.json")
REFRESH_SECONDS = 6 * 60 * 60
RETRY_SECONDS = (5 * 60, 15 * 60, 60 * 60)   # after a failed download: 5 min, 15 min, then hourly
STALE_DAYS = 7   # older than this, the prompt is told the list may be out of date
MAX_COUNTRIES_PER_PROMPT = 6
MAX_LEADERS_PER_COUNTRY = 6
MIN_COUNTRIES = 150  # the page lists about 205; far fewer means it was misread
WIKI_URL = "https://en.wikipedia.org/w/index.php"
LIST_PAGE = "List of current heads of state and government"
# Wikimedia asks automated clients to identify themselves.
USER_AGENT = "SecretFeedsRewriter/1.2 (https://secret-feeds-ai.onrender.com; world leaders list; python-requests)"

# Common ways news copy refers to a place that its name, demonym and capital don't cover.
# Keyed by country code, or by name where there is no code. ALL-CAPS and dotted aliases
# are matched exactly ("US" must not match "us").
ALIASES = {
    "US": ["US", "U.S.", "USA", "America", "American", "Americans", "White House", "Pentagon", "Washington",
           "American Samoa"],
    "GB": ["UK", "U.K.", "Britain", "Britons", "Downing Street", "England", "Scotland", "Scottish", "Wales", "Welsh",
           "Northern Ireland", "Northern Irish"],
    "DK": ["Greenland", "Greenlandic", "Faroe Islands"],
    "RU": ["Kremlin"],
    "UA": ["Zelensky", "Zelenskiy"],
    "AE": ["UAE", "Emirati", "Emiratis", "MBZ"],
    "SA": ["Saudi", "Saudis", "MBS"],
    "CD": ["DRC", "DR Congo", "Congo-Kinshasa"],
    "CG": ["Congo-Brazzaville"],
    "KR": ["South Korean"],
    "KP": ["North Korean"],
    "IL": ["IDF"],
    "IR": ["IRGC"],
    "PS": ["Gaza", "West Bank", "Palestinian", "Palestinians"],
    "TR": ["Türkiye"],
    "CN": ["PRC", "Xi"],
    "BR": ["Lula"],
    "ID": ["Prabowo"],
    "TW": ["Taiwanese"],
    "VA": ["Pope", "Holy See", "Vatican"],
    "CI": ["Côte d'Ivoire", "Ivorian"],
    "CV": ["Cabo Verde"],
    "TL": ["East Timor"],
    "CZ": ["Czechia"],
    "MM": ["Burma", "Burmese"],
    "SZ": ["Swaziland", "eSwatini"],
    "NL": ["Holland"],
    "EU": ["EU", "Brussels", "European Commission", "European Council"],
    "EH": ["Western Sahara", "Polisario", "Sahrawi"],
    "Northern Cyprus": ["TRNC", "Turkish Cypriot", "Turkish Cypriots"],
}

_lock = threading.Lock()
# source: where the list in use came from. last_error: why the last download failed, if it did.
_cache = {"countries": [], "fetched_at": None, "source": None, "last_error": None}


# ── READING THE PAGE ──────────────────────────────────────────────────────────
# The page is a set of tables. A country's row starts with a header cell holding
# {{flag|Country}}; the cells after it read "Office – Person", sometimes wrapped in
# {{small|…}} (acting leaders and stand-ins) or a colour template. Anything this reader
# doesn't recognise is skipped: a missing name costs little, a wrong one costs a lot.
SKIP_SECTIONS = {"alternative governments"}   # rival governments and governments in exile
_WRAPPERS = {"success", "operational", "small", "smaller", "nowrap", "nobr", "center", "big"}
_SPACED_DASH = {"snd", "spnd", "sndash", "spndash", "spaced ndash", "spaced en dash"}
# Stand-ins for a head of state who lives elsewhere. Left out: they are rarely the story,
# and their surnames (Williams, Rose) would match unrelated news.
_STAND_INS = re.compile(r"governor[- ]general|representative", re.I)
_NOT_A_NAME = {"vacant", "none", "disputed", "tbd", "tba", "n/a", "unknown"}
_TEMPORARY = re.compile(r"^(?:acting|interim|caretaker|transitional)\s+", re.I)


def _drop_templates(text: str, names: tuple[str, ...]) -> str:
    """Remove {{name …}} templates (footnotes), including any templates nested inside."""
    start = re.compile(r"\{\{\s*(?:" + "|".join(names) + r")\b", re.I)
    out, i = [], 0
    while True:
        m = start.search(text, i)
        if not m:
            out.append(text[i:])
            return "".join(out)
        out.append(text[i:m.start()])
        depth, j = 0, m.start()
        while j < len(text):
            if text.startswith("{{", j):
                depth, j = depth + 1, j + 2
            elif text.startswith("}}", j):
                depth, j = depth - 1, j + 2
                if depth == 0:
                    break
            else:
                j += 1
        i = j


def _cell_text(cell: str) -> str | None:
    """One table cell as plain text, or None if it holds markup this reader doesn't know."""
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", cell)       # [[Target|Label]] → Label
    for _ in range(6):                                                 # unwrap {{small|…}} and the like, innermost first
        m = re.search(r"\{\{([^{}]*)\}\}", s)
        if not m:
            break
        parts = m.group(1).split("|")
        name = parts[0].strip().lower()
        if name in _WRAPPERS and len(parts) > 1:
            inner = parts[-1]
        elif name in _SPACED_DASH:
            inner = " – "
        elif len(parts) == 1:
            inner = " "
        else:
            return None
        s = s[:m.start()] + inner + s[m.end():]
    if re.search(r"[{}\[\]]", s):
        return None
    s = re.sub(r"<[^>]*>", " ", s).replace("&nbsp;", " ").lstrip("|")
    if "|" in s:                                                       # "rowspan=2 |President – X"
        s = s.rsplit("|", 1)[1]
    s = re.sub(r'^(?:\s*[a-z-]+\s*=\s*(?:"[^"]*"|\S+))+', "", s)       # "colspan=2 President – X"
    return re.sub(r"\s+", " ", s).strip()


def _office_and_people(cell: str) -> tuple[str, list[str]] | None:
    """("Prime Minister", ["Mark Carney"]) from a cell that reads "Office – Person"."""
    if "''" in cell:        # italics mark leaders who have not taken office yet, and ''Vacant''
        return None
    text = _cell_text(cell)
    parts = re.split(r"\s[–—]\s", text) if text else []
    if len(parts) != 2:
        return None
    office, people = parts[0].strip(), parts[1].strip()
    if not 2 <= len(office) <= 70 or re.search(r"[=<>|]", office) or _STAND_INS.search(office):
        return None
    names = []
    for name in re.split(r"\s+and\s+|\s*[,;&]\s*", people):
        name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()           # "X (acting)" → "X"
        if (not 2 <= len(name) <= 60 or name.lower() in _NOT_A_NAME
                or re.search(r"[=<>|\d]", name) or not name[0].isupper()):
            return None
        names.append(name)
    return office, names


def _country_name(flag: re.Match) -> str:
    name = re.sub(r"\s*\([^)]*\)$", "", flag.group(1).strip())         # "Georgia (country)" → "Georgia"
    shown = re.search(r"\|\s*name\s*=\s*([^|{}]+)", flag.group(2) or "")
    if shown and "," not in shown.group(1):                            # "Kingdom of the Netherlands|name=Netherlands"
        name = shown.group(1).strip()                                  # but not "Bahamas|name=Bahamas, The"
    return name


def _drop_shadowed(leaders: list[dict]) -> list[dict]:
    """When the page lists an acting holder of an office and, separately, its regular
    holder, the regular one is absent, detained or disputed. Only the acting holder is
    passed on; the other's title is left to the story's own wording."""
    acting = {_TEMPORARY.sub("", l["office"]): l["name"] for l in leaders if _TEMPORARY.match(l["office"])}
    return [l for l in leaders if acting.get(l["office"], l["name"]) == l["name"]]


def parse_leaders(wikitext: str) -> list[dict]:
    """[{"country": "Kenya", "leaders": [{"office": "President", "name": "William Ruto"}]}, …]
    in the page's own order."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    text = re.sub(r"<ref\b[^>]*/>", "", text, flags=re.I)
    text = re.sub(r"<ref\b[^>]*>.*?</ref>", "", text, flags=re.S | re.I)
    text = _drop_templates(text, ("efn", "refn", "sfn"))
    found: dict[str, list[dict]] = {}
    for section in re.split(r"^(?===[^=])", text, flags=re.M):
        heading = re.match(r"==\s*(.*?)\s*==", section)
        if heading and re.sub(r"[^a-z ]", "", heading.group(1).lower()).strip() in SKIP_SECTIONS:
            continue
        current = None
        for row in re.split(r"^\|-.*$", section, flags=re.M):
            lines = row.split("\n")
            # A row's first header cell names the country. A second one, in the smaller
            # tables, names who else claims the territory and is not the row's subject.
            header = next((l for l in lines if l.startswith("!") and re.search(r'scope\s*=\s*"?row', l)), None)
            if header is not None:
                flag = re.search(r"\{\{flag(?:country|u)?\|([^{}|]+)((?:\|[^{}]*)?)\}\}", header)
                current = _country_name(flag) if flag else None
                if current in found:            # listed twice: keep the first
                    current = None
                elif current:
                    found[current] = []
            for line in lines:
                if line.startswith("|}"):       # end of the table
                    current = None
                elif current and line.startswith("|"):
                    for cell in line.split("||"):
                        pair = _office_and_people(cell)
                        for name in pair[1] if pair else ():
                            entry = {"office": pair[0], "name": name}
                            if entry not in found[current]:
                                found[current].append(entry)
    return [{"country": c, "leaders": _drop_shadowed(leaders)} for c, leaders in found.items()]


# ── DOWNLOAD + BUILD ──────────────────────────────────────────────────────────
class DownloadError(Exception):
    """A failed request. retry_after: seconds the site asked us to wait (0 if none)."""

    def __init__(self, message: str, retry_after: int = 0):
        super().__init__(message)
        self.retry_after = retry_after


def _download(title: str = LIST_PAGE, hops: int = 1) -> str:
    """The page's source text. Follows one redirect, in case the page is renamed."""
    r = requests.get(
        WIKI_URL,
        params={"title": title, "action": "raw"},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    if r.status_code == 429:   # too many requests: the site says how long to stay away
        wait = r.headers.get("Retry-After", "")
        raise DownloadError("Wikipedia is rate-limiting this server (HTTP 429)", int(wait) if wait.isdigit() else 0)
    if r.status_code != 200:
        raise DownloadError(f"Wikipedia answered HTTP {r.status_code}")
    r.encoding = "utf-8"
    text = r.text
    moved = re.match(r"\s*#REDIRECT\s*\[\[([^\]|#]+)", text, re.I)
    if moved and hops:
        return _download(moved.group(1).strip(), hops - 1)
    return text


_known: dict[str, dict] | None = None


def _known_countries() -> dict[str, dict]:
    """Country code, adjective, demonyms and capitals for each country, from the copy
    shipped with the code. They don't change with governments, so they aren't downloaded."""
    global _known
    if _known is None:
        try:
            data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
            _known = {c["country"]: c for c in data["countries"]}
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("⚠️  world_leaders_seed.json is missing or unreadable: matching by country name only")
            _known = {}
    return _known


def build_records(parsed: list[dict], known: dict[str, dict]) -> list[dict]:
    """One record per country that has at least one office holder."""
    records = []
    for item in parsed:
        if not item["leaders"]:
            continue
        facts = known.get(item["country"], {})
        records.append({
            "country": item["country"],
            "iso": facts.get("iso"),
            "adjective": facts.get("adjective") or "",
            "demonyms": list(facts.get("demonyms") or []),
            "capitals": list(facts.get("capitals") or []),
            "leaders": item["leaders"][:MAX_LEADERS_PER_COUNTRY],
        })
    return records


def _too_different(new: list[dict], old: list[dict]) -> bool:
    """True when over a third of the countries share no name with the list in use. That
    many governments don't change at once: the page's layout did, and is being misread."""
    before = {r["country"]: {l["name"] for l in r["leaders"]} for r in old}
    both = [r for r in new if r["country"] in before]
    changed = sum(1 for r in both if not before[r["country"]] & {l["name"] for l in r["leaders"]})
    return len(both) >= 30 and changed * 3 > len(both)


_retry_after = 0   # seconds the site asked us to wait after the last failed download


def refresh() -> bool:
    """Download the page and save the list. Returns True on success."""
    global _retry_after
    try:
        records = build_records(parse_leaders(_download()), _known_countries())
        if len(records) < MIN_COUNTRIES:  # something is off; keep the old copy
            raise ValueError(f"only {len(records)} countries could be read from the page")
        with _lock:
            current = list(_cache["countries"])
        if _cache_age_seconds() < 90 * 86400 and _too_different(records, current):
            raise ValueError("the page reads very differently from the last copy, so it was not used")
        data = {"fetched_at": datetime.now(timezone.utc).isoformat(), "countries": records}
        with _lock:
            _cache.update(data, source="Wikipedia download", last_error=None)
        _retry_after = 0
        log.info(f"🌍 World leaders refreshed: {len(records)} countries")
        try:   # saving is a bonus: a read-only disk must not undo a good download
            tmp = CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(CACHE_FILE)
        except OSError as e:
            log.warning(f"⚠️  Couldn't save the world leaders list ({str(e)[:80]}); using it from memory")
        return True
    except Exception as e:
        _retry_after = getattr(e, "retry_after", 0)
        reason = f"{type(e).__name__}: {str(e)[:160]}"
        with _lock:
            _cache["last_error"] = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {reason}"
        log.warning(f"⚠️  World leaders refresh failed ({reason}), keeping previous data")
        return False


def _usable(data) -> bool:
    """A saved list in the current format (older versions of this tool saved another one)."""
    try:
        return bool(data["countries"]) and all(
            c["country"] and c["leaders"] and all(l["office"] and l["name"] for l in c["leaders"])
            for c in data["countries"])
    except (KeyError, TypeError):
        return False


def load_cache() -> None:
    """Start from the newest copy on hand: the last download saved here, or the copy
    shipped with the code."""
    best = None
    for path, source in ((CACHE_FILE, "saved download"), (SEED_FILE, "copy shipped with the code")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _usable(data) and (best is None or str(data.get("fetched_at") or "") > str(best[0].get("fetched_at") or "")):
            best = (data, source)
    if best:
        with _lock:
            _cache.update(countries=best[0]["countries"], fetched_at=best[0].get("fetched_at"), source=best[1])


def _next_wait(failures: int) -> int:
    """Seconds to wait before trying again after `failures` failed downloads in a row."""
    return max(RETRY_SECONDS[min(failures, len(RETRY_SECONDS)) - 1], _retry_after)


def _cache_age_seconds() -> float:
    try:
        fetched = datetime.fromisoformat(_cache.get("fetched_at") or "")
        return (datetime.now(timezone.utc) - fetched).total_seconds()
    except (ValueError, TypeError):   # no date, or one this code can't read: treat as very old
        return float("inf")


def start_background_refresh() -> None:
    """Load the copy on hand, then download now if it's stale and every six hours after."""
    load_cache()

    def loop():
        failures = 0
        while True:
            if _cache_age_seconds() >= REFRESH_SECONDS or not _cache["countries"]:
                if refresh():
                    failures = 0
                else:   # try again soon rather than in an hour: the app may not stay up that long
                    failures += 1
                    time.sleep(_next_wait(failures))
                    continue
            time.sleep(60 * 60)  # check hourly; download only when the list is six hours old

    threading.Thread(target=loop, daemon=True, name="world-leaders-refresh").start()


# ── MATCHING ──────────────────────────────────────────────────────────────────
def _unaccent(text: str) -> str:
    """Accents off, so "Erdogan" finds "Erdoğan" and "Sao Tome" finds "São Tomé"."""
    text = text.replace("’", "'").replace("‘", "'").replace("ʻ", "'")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _flag_codes(text: str) -> set[str]:
    """ISO codes from flag emojis: 🇭🇺 → HU."""
    ri = [ord(c) - 0x1F1E6 for c in text if 0x1F1E6 <= ord(c) <= 0x1F1FF]
    return {chr(65 + ri[i]) + chr(65 + ri[i + 1]) for i in range(0, len(ri) - 1, 2)}


_OFFICIAL_PREFIX = re.compile(
    r"^(?:the\s+)?(?:people's\s+|democratic\s+|federal\s+|islamic\s+|federated\s+)*"
    r"(?:republic|kingdom|state|states|commonwealth|principality|sultanate|union|emirate)\s+of\s+(?:the\s+)?", re.I)


def _short_name(country: str) -> str:
    """The everyday name inside an official one: "Federated States of Micronesia" → "Micronesia"."""
    short = _OFFICIAL_PREFIX.sub("", country or "")
    return short if short != country and len(short) >= 4 else ""


# Surnames that are also everyday words. "Friday" would pull Saint Vincent's prime minister
# into every story that happened on a Friday.
_EVERYDAY_WORDS = set("""Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April
    May June July August September October November December Brown White Black Green Gray Grey King Queen
    Prince Young Long Rose Rice Price Bush Hill Wood Stone Day West East North South""".split())


def _surnames(rec: dict) -> list[str]:
    out = []
    for leader in rec["leaders"]:
        if "co-prince" in leader["office"].lower():     # France's president is also a prince of Andorra:
            continue                                    # "Macron" should bring up France, not Andorra
        last = re.sub(r"^(?:al|el)-", "", leader["name"].split()[-1], flags=re.I)   # "al-Sharaa" → "Sharaa"
        if (len(last) >= 4 and last[0].isupper() and last not in _EVERYDAY_WORDS
                and not re.fullmatch(r"[IVXL]+", last)):                            # not the "VIII" of "Haakon VIII"
            out.append(last)
    return out


_matcher_for: tuple = (None, None, None)   # (the list it was built from, pattern, entries)


def _matcher(records: list[dict]):
    """One search pattern for every way a story can refer to a country, longest phrases
    first, so "South Sudan" is read as South Sudan and not also as Sudan, and "Costa Rica"
    doesn't count as a mention of someone surnamed Costa."""
    global _matcher_for
    if _matcher_for[0] is records:
        return _matcher_for[1], _matcher_for[2]
    entries: dict[str, list[tuple[str, bool, int]]] = {}   # phrase, lower-cased → [(as written, exact case only, record)]

    def add(phrase: str, i: int, exact: bool = False):
        phrase = _unaccent(phrase or "").strip()
        if len(phrase) >= 2:
            entries.setdefault(phrase.casefold(), []).append((phrase, exact, i))

    for i, rec in enumerate(records):
        for phrase in [rec["country"], _short_name(rec["country"])] + rec["capitals"] + _surnames(rec):
            add(phrase, i)
        for demonym in rec["demonyms"]:
            add(demonym, i)
            add(demonym + "s", i)                           # "Kenyans", "Russians"
        for alias in ALIASES.get(rec.get("iso") or rec["country"], []):
            add(alias, i, exact=alias.isupper() or "." in alias)
    phrases = sorted(entries, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in phrases) + r")(?!\w)", re.I)
    _matcher_for = (records, pattern, entries)
    return pattern, entries


def countries_in(text: str) -> list[dict]:
    """Countries a piece of text refers to, most mentions first."""
    with _lock:
        records = _cache["countries"]
    if not records or not text:
        return []
    pattern, entries = _matcher(records)
    # A name has to start with a capital to count, so "Turkey" matches and "turkey" doesn't,
    # nor "polish", "china" or "friday". A post written entirely in lower case is let off.
    any_case = text == text.lower()
    found: dict[int, set[str]] = {}
    for m in pattern.finditer(_unaccent(text)):
        seen = m.group(0)
        for phrase, exact, i in entries.get(seen.casefold(), ()):
            if (seen == phrase) if exact else (any_case or seen[0].isupper() or not phrase[0].isupper()):
                found.setdefault(i, set()).add(phrase)
    flags = _flag_codes(text)
    scored = []
    for i, rec in enumerate(records):
        hits = len(found.get(i, ())) + (2 if rec.get("iso") in flags else 0)
        if hits:
            scored.append((-hits, i))
    return [records[i] for _, i in sorted(scored)[:MAX_COUNTRIES_PER_PROMPT]]


def describe(rec: dict) -> str:
    """One line for the prompt, e.g.
    Hungary (Hungarian): President: András Baka. Prime Minister: Péter Magyar."""
    offices_of: dict[str, list[str]] = {}       # one person can hold several offices
    for leader in rec["leaders"]:
        offices_of.setdefault(leader["name"], []).append(leader["office"])
    holders_of: dict[str, list[str]] = {}       # and one office can have several holders
    for name, offices in offices_of.items():
        holders_of.setdefault(" and ".join(offices), []).append(name)
    parts = [f"{office}: {', '.join(names).rstrip('.')}." for office, names in holders_of.items()]
    adjective = f" ({rec['adjective']})" if rec.get("adjective") else ""
    return f"{rec['country']}{adjective}: " + " ".join(parts)


def facts_for(text: str) -> str:
    """Prompt lines for the countries in this text, or a note if none matched."""
    recs = countries_in(text)
    if not recs:
        return "(no country list available for this story)"
    fetched = (_cache.get("fetched_at") or "")[:10]
    note = f"(Source: Wikipedia, checked {fetched})"
    age_days = int(_cache_age_seconds() // 86400) if fetched else 0
    if age_days >= STALE_DAYS:   # downloads have been failing: don't let an old list overrule the news
        note = (f"(Source: Wikipedia, checked {fetched}, {age_days} days ago. It may be out of date: "
                "if the input names a different office holder, the input is right.)")
    return "\n".join(f"- {describe(r)}" for r in recs) + "\n" + note
