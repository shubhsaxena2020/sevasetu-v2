"""Truth gate: every tailored bullet must be backed by the facts it cites.

The generator returns {text, fact_ids}. This deterministic verifier checks numbers, years,
skills, organisations and inflating qualifiers against the cited facts only. Anything not
supported is a violation and the bullet is dropped (or sent back for a rewrite).
"""

import re
from dataclasses import dataclass, field

from sevasetu.domain.people import Fact

# Words that turn a modest fact into a bigger claim. Allowed only if a cited fact says it too.
QUALIFIERS = {
    "led", "lead", "leader", "headed", "head", "managed", "manager", "supervised", "founded",
    "founder", "co-founded", "cofounder", "owner", "senior", "expert", "advanced", "fluent",
    "proficient", "certified", "award", "awarded", "winner", "won", "first", "1st", "top",
    "best", "national", "international", "published", "patent", "director", "chief", "ceo",
}

_NUM = re.compile(r"(?<![\w.])(?:₹|rs\.?\s?|inr\s?)?(\d[\d,]*(?:\.\d+)?)\s*(%|k|l|lakh|lakhs|cr|crore|\+)?", re.I)
_YEAR = re.compile(r"\b(19[5-9]\d|20\d\d)\b")
_ORG_AFTER = re.compile(r"\b(?:at|with|for|from)\s+((?:[A-Z][\w&.-]*)(?:\s+[A-Z][\w&.-]*)*)")
_WORD = re.compile(r"[a-z0-9][a-z0-9+#.-]*", re.I)
_MULT = {"k": 1e3, "l": 1e5, "lakh": 1e5, "lakhs": 1e5, "cr": 1e7, "crore": 1e7}


def _numbers(text: str) -> set[float]:
    out = set()
    for m in _NUM.finditer(text):
        raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
        try:
            v = float(raw)
        except ValueError:
            continue
        if _YEAR.fullmatch(m.group(1)):
            continue  # years are checked separately
        out.add(v * _MULT.get(unit, 1))
    return out


def _words(text: str) -> set[str]:
    return {w.lower().strip(".") for w in _WORD.findall(text)}


@dataclass
class Violation:
    kind: str  # no_citation | unknown_fact | number | year | skill | org | qualifier
    token: str


@dataclass
class GateResult:
    ok: bool
    violations: list[Violation] = field(default_factory=list)


def check_bullet(
    text: str,
    fact_ids: list[str],
    facts: dict[str, Fact],
    person_id: str,
    skill_vocab: set[str] = frozenset(),
    org_vocab: set[str] = frozenset(),
) -> GateResult:
    v: list[Violation] = []
    if not fact_ids:
        return GateResult(False, [Violation("no_citation", text[:40])])
    cited = []
    for fid in fact_ids:
        f = facts.get(fid)
        if f is None or f.person_id != person_id:
            v.append(Violation("unknown_fact", fid))
        else:
            cited.append(f)
    support = " ".join(f.value for f in cited)
    s_words, s_nums, s_years = _words(support), _numbers(support), set(_YEAR.findall(support))
    s_lower = support.lower()

    for n in _numbers(text) - s_nums:
        v.append(Violation("number", f"{n:g}"))
    for y in set(_YEAR.findall(text)) - s_years:
        v.append(Violation("year", y))

    t_lower = text.lower()
    for sk in skill_vocab:
        skl = sk.lower()
        # substring test first: compiling a regex per vocabulary entry per bullet is the cost, not the match
        if skl in t_lower and skl not in s_lower and re.search(rf"(?<![\w]){re.escape(skl)}(?![\w])", t_lower):
            v.append(Violation("skill", sk))
    for org in org_vocab:
        if org.lower() in t_lower and org.lower() not in s_lower:
            v.append(Violation("org", org))
    for m in _ORG_AFTER.finditer(text):
        name = m.group(1)
        if name.lower() not in s_lower and not any(o.lower() == name.lower() for o in org_vocab):
            v.append(Violation("org", name))

    for q in (_words(text) & QUALIFIERS) - s_words:
        v.append(Violation("qualifier", q))

    # de-duplicate while keeping order
    seen, uniq = set(), []
    for x in v:
        if (x.kind, x.token) not in seen:
            seen.add((x.kind, x.token))
            uniq.append(x)
    return GateResult(not uniq, uniq)


def gate_document(bullets: list[dict], facts: dict[str, Fact], person_id: str, **vocab) -> tuple[list[dict], list[dict]]:
    """Split generated bullets into (kept, rejected-with-reasons)."""
    kept, rejected = [], []
    for b in bullets:
        r = check_bullet(b["text"], b.get("fact_ids", []), facts, person_id, **vocab)
        if r.ok:
            kept.append(b)
        else:
            rejected.append({**b, "violations": [(x.kind, x.token) for x in r.violations]})
    return kept, rejected
