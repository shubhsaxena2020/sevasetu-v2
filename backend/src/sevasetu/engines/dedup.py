"""Cross-source de-duplication: exact key first, then MinHash-LSH confirmed by exact Jaccard.

A cluster's id is its smallest opportunity id, so re-runs give the same ids.
"""

import hashlib
import re
from collections.abc import Callable

from datasketch import MinHash, MinHashLSH

from sevasetu.domain.opportunity import Opportunity

NUM_PERM = 128
JACCARD_MIN = 0.8
COSINE_MIN = 0.92
_PUNCT = re.compile(r"[^\w\s]")
_WS = re.compile(r"\s+")


def _norm(s: str | None) -> str:
    return _WS.sub(" ", _PUNCT.sub(" ", (s or "").lower())).strip()


def content_key(opp: Opportunity) -> str:
    parts = [_norm(opp.org.name), _norm(opp.title), _norm(opp.location.city), opp.type.value]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def shingles(text: str, k: int = 3) -> set[str]:
    w = _norm(text).split()
    if len(w) < k:
        return {" ".join(w)} if w else set()
    return {" ".join(w[i : i + k]) for i in range(len(w) - k + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a or b else 1.0


class Deduper:
    def __init__(self, threshold: float = 0.6, cosine: Callable[[str, str], float] | None = None):
        # LSH threshold sits below JACCARD_MIN so true matches surface as candidates; exact
        # Jaccard (or cosine) then confirms.
        self.lsh = MinHashLSH(threshold=threshold, num_perm=NUM_PERM)
        self.sh: dict[str, set[str]] = {}
        self.cosine = cosine

    def _mh(self, sh: set[str]) -> MinHash:
        m = MinHash(num_perm=NUM_PERM, seed=1)
        for s in sorted(sh):
            m.update(s.encode())
        return m

    def add(self, opp_id: str, text: str) -> None:
        sh = shingles(text)
        self.sh[opp_id] = sh
        self.lsh.insert(opp_id, self._mh(sh))

    def candidates(self, text: str, exclude: str | None = None) -> list[str]:
        sh = shingles(text)
        out = []
        for cid in sorted(self.lsh.query(self._mh(sh))):
            if cid == exclude:
                continue
            if jaccard(sh, self.sh[cid]) >= JACCARD_MIN or (
                self.cosine is not None and self.cosine(exclude or "", cid) >= COSINE_MIN
            ):
                out.append(cid)
        return out


def _text(o: Opportunity) -> str:
    return f"{o.title} {o.description_md}"


def cluster(opps: list[Opportunity], cosine: Callable[[str, str], float] | None = None) -> dict[str, str]:
    parent = {o.id: o.id for o in opps}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    by_key: dict[str, str] = {}
    for o in sorted(opps, key=lambda o: o.id):
        k = content_key(o)
        if k in by_key:
            union(by_key[k], o.id)
        else:
            by_key[k] = o.id

    d = Deduper(cosine=cosine)
    ordered = sorted(opps, key=lambda o: o.id)
    for o in ordered:
        d.add(o.id, _text(o))
    for o in ordered:
        for c in d.candidates(_text(o), exclude=o.id):
            union(o.id, c)
    return {o.id: find(o.id) for o in opps}
