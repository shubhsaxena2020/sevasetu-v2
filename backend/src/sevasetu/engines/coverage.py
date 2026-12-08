"""Coverage gaps: where seekers are many and open postings are few.

Seekers carry a district; postings carry a city (some also a district). The two are joined on a
normalised name (lower case, alias table for the usual spelling differences). Postings with no
place of their own are `remote` and counted once, separately, never added to any area.
Cells under MIN_PEOPLE seekers are suppressed (k-anonymity): they are counted, not listed.
"""

import re
import statistics
from collections import Counter

MIN_PEOPLE = 10
GAP_BELOW = 10.0  # fewer than 10 open postings per 100 seekers is flagged "gap"
ALIASES = {  # spelling / renaming differences between the seekers' districts and the postings' cities
    "ahmadabad": "ahmedabad", "bangalore": "bengaluru", "bangalore urban": "bengaluru", "bengaluru urban": "bengaluru",
    "mumbai suburban": "mumbai", "mumbai city": "mumbai", "allahabad": "prayagraj", "gurugram": "gurgaon",
    "calcutta": "kolkata", "madras": "chennai", "bombay": "mumbai", "poona": "pune", "new delhi": "delhi",
    "north delhi": "delhi", "south delhi": "delhi", "east delhi": "delhi", "west delhi": "delhi",
    "central delhi": "delhi", "gautam buddha nagar": "noida",
}
NO_PLACE = {"", "offline", "remote", "online", "work from home", "wfh", "india", "pan india"}


def norm(name: str | None) -> str | None:
    if not name:
        return None
    n = re.sub(r"[^a-z ]", " ", name.lower())
    n = re.sub(r"\s+", " ", n).strip()
    n = ALIASES.get(n, n)
    return None if n in NO_PLACE else n


def compute(people_by_district: dict[str, int], posting_places: list[tuple[str | None, str | None, bool]]) -> dict:
    """people_by_district: district -> seekers. posting_places: (city, district, remote) per open posting."""
    area_opps: Counter = Counter()
    remote = unplaced = 0
    for city, district, is_remote in posting_places:
        keys = {k for k in (norm(city), norm(district)) if k}
        if not keys:
            if is_remote:
                remote += 1
            else:
                unplaced += 1  # on-site but no place we can read
            continue
        for k in keys:
            area_opps[k] += 1
    people: Counter = Counter()
    label: dict[str, Counter] = {}
    for d, n in people_by_district.items():
        k = norm(d)
        if not k:
            continue
        people[k] += n
        label.setdefault(k, Counter())[d] += n
    rows, small = [], 0
    for k, n in people.items():
        if n < MIN_PEOPLE:
            small += 1
            continue
        opps = area_opps.get(k, 0)
        rows.append({"area": label[k].most_common(1)[0][0], "seekers": n, "opportunities": opps,
                     "opps_per_100_seekers": round(100 * opps / n, 1)})
    med = statistics.median(r["opps_per_100_seekers"] for r in rows) if rows else 0.0
    for r in rows:
        r["flag"] = "gap" if r["opps_per_100_seekers"] < GAP_BELOW else "ok"
    rows.sort(key=lambda r: (r["opps_per_100_seekers"], -r["seekers"], r["area"]))
    return {
        "rows": rows, "median_opps_per_100_seekers": round(med, 1), "min_people": MIN_PEOPLE, "gap_below": GAP_BELOW,
        "gaps": sum(r["flag"] == "gap" for r in rows),
        "areas_total": len(people), "areas_shown": len(rows), "areas_suppressed": small,
        "seekers_total": sum(people.values()),
        "seekers_in_suppressed_areas": sum(n for n in people.values() if n < MIN_PEOPLE),
        "remote_opportunities": remote, "unplaced_onsite_opportunities": unplaced,
    }
