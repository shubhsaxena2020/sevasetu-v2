import json
import re

import numpy as np
import pytest

from sevasetu.domain.people import Fact, FactKind, FactSource
from sevasetu.domain.ranking import Criterion, CriterionKind, Evidence, Met, Rubric
from sevasetu.engines import calibration, evidence, fairness
from sevasetu.engines.fit import fit as fit_score
from sevasetu.engines.ranker import Calibrator, Candidate, alias, gaps, rank_pool, score, why_not_higher

RUBRIC = Rubric(
    id="r1",
    opportunity_id="o1",
    version=3,
    criteria=[
        Criterion(id="sql", text="SQL", kind=CriterionKind.must, weight=3),
        Criterion(id="excel", text="Excel", kind=CriterionKind.nice, weight=1),
        Criterion(id="comm", text="Communication", kind=CriterionKind.must, weight=2),
    ],
)


def ev(cid, met, source="document", conf=1.0):
    return Evidence(criterion_id=cid, met=met, source=source, confidence=conf)


def test_score_weights_and_source():
    full_verified = [ev("sql", Met.yes, "verified_credential"), ev("excel", Met.yes, "verified_credential"),
                     ev("comm", Met.yes, "verified_credential")]
    assert score(RUBRIC, full_verified) == pytest.approx(1.0)
    # same facts, only self-claimed: lower
    claimed = [e.model_copy(update={"source": "self_claim"}) for e in full_verified]
    assert score(RUBRIC, claimed) == pytest.approx(0.6)
    # partial SQL, nothing else
    assert score(RUBRIC, [ev("sql", Met.partial, "verified_credential")]) == pytest.approx(0.25)


def test_unknown_is_not_no_but_both_score_zero_and_are_flagged_differently():
    g = gaps(RUBRIC, [ev("sql", Met.no), ev("comm", Met.unknown)])
    assert "missing_must:sql" in g
    assert "unknown:comm" in g
    assert "unknown:excel" in g  # no evidence row at all = unknown


def test_missing_must_never_excludes():
    pool = [Candidate("a", [ev("sql", Met.no), ev("comm", Met.yes), ev("excel", Met.yes)])]
    res = rank_pool(RUBRIC, pool)
    assert len(res) == 1 and res[0].rank == 1
    assert "missing_must:sql" in res[0].gaps


def test_blind_alias_is_stable_and_nameless():
    a = alias("app-123", 3)
    assert a == alias("app-123", 3) and a.startswith("C-") and "123" not in a
    assert alias("app-123", 4) != a  # new rubric version, new pseudonyms


def test_rank_pool_order_deterministic_and_only_shortlist_or_hold():
    pool = [
        Candidate("x", [ev("sql", Met.yes, "verified_credential"), ev("comm", Met.yes)]),
        Candidate("y", [ev("sql", Met.partial), ev("comm", Met.partial)]),
        Candidate("z", [ev("sql", Met.yes, "verified_credential"), ev("comm", Met.yes)]),  # ties x
    ]
    r1, r2 = rank_pool(RUBRIC, pool), rank_pool(RUBRIC, list(reversed(pool)))
    assert [r.application_id for r in r1] == [r.application_id for r in r2]
    assert [r.rank for r in r1] == [1, 2, 3]
    assert r1[-1].application_id == "y"
    assert {r.recommendation for r in r1} <= {"shortlist", "hold"}


def test_guard_flag_holds_but_does_not_change_score():
    e = [ev("sql", Met.yes, "verified_credential"), ev("comm", Met.yes, "verified_credential"), ev("excel", Met.yes)]
    res = {r.application_id: r for r in rank_pool(RUBRIC, [Candidate("a", e), Candidate("b", e, ["hidden_text_injection"])])}
    clean, flagged = res["a"], res["b"]
    assert clean.score_raw == flagged.score_raw
    assert flagged.recommendation == "hold" and flagged.guard_flags == ["hidden_text_injection"]


def test_why_not_higher_names_the_criteria():
    me = [ev("sql", Met.partial), ev("comm", Met.yes)]
    above = [ev("sql", Met.yes, "verified_credential"), ev("comm", Met.yes)]
    assert why_not_higher(RUBRIC, me, above) == ["sql"]


def test_calibrator_monotone_with_ci_and_n():
    rng = np.random.default_rng(0)
    s = rng.uniform(0, 1, 400)
    y = (rng.uniform(0, 1, 400) < s).astype(int)  # true P(shortlist) = score
    cal = Calibrator().fit(s, y)
    lo_p, hi_p = cal.predict(0.2)[0], cal.predict(0.9)[0]
    assert lo_p < hi_p
    assert abs(cal.predict(0.5)[0] - 50) < 15
    p, lo, hi = cal.predict(0.5)
    assert lo <= p <= hi and cal.n == 400
    with pytest.raises(ValueError):
        Calibrator().fit([0.1, 0.2], [1, 1])


def test_keyword_stuffing_without_evidence_does_not_move_score():
    """The coach's promise: adding words with no evidence leaves the score unchanged."""
    before = [ev("sql", Met.unknown), ev("comm", Met.yes)]
    stuffed = [ev("sql", Met.unknown, conf=1.0), ev("comm", Met.yes)]  # evidence extractor found no proof
    assert score(RUBRIC, before) == score(RUBRIC, stuffed)
    verified = [ev("sql", Met.yes, "verified_credential"), ev("comm", Met.yes)]
    assert score(RUBRIC, verified) > score(RUBRIC, before)


# ---- demo tuning: keyword stuffing, calibration, fit, fairness probe --------------------------

def _gig():
    from sevasetu.seed import demo

    return demo.gig_rubric()


def fact(i, text, src=FactSource.self_claim, kind=FactKind.skill, conf=0.9):
    return Fact(id=f"f{i}", person_id="p", kind=kind, value=text, source=src, confidence=conf)


def test_keyword_stuffing_facts_never_move_the_score():
    rub = _gig()
    base = [fact(1, "Canva", FactSource.document), fact(2, "Languages: Hindi, English")]
    s0 = score(rub, evidence.extract(rub, base))
    for text in ["Canva, graphic design, portfolio, past design work, posters, social media, Hindi",
                 "Expert in Canva graphic design portfolio posters social media Hindi, highly skilled, excellent skills",
                 "portfolio portfolio portfolio design design posters", "Social Media", "Hindi"]:
        stuffed = [*base, fact(3, text)]
        assert score(rub, evidence.extract(rub, stuffed)) == s0, text
        assert [f.id for f in evidence.echoes(rub, stuffed)] == ["f3"]
    described = [*base, fact(3, "Portfolio of 4 posters I made for school events")]
    verified = [*base, fact(3, "Designed posters and a social media kit for the library drive", FactSource.verified_credential,
                            FactKind.project)]
    assert s0 < score(rub, evidence.extract(rub, described)) < score(rub, evidence.extract(rub, verified))


def test_default_calibrator_is_deterministic_monotone_and_honest():
    cal = calibration.default()
    assert calibration.default() is cal and cal.n == calibration.N_OUTCOMES and cal.version == calibration.VERSION
    pts = [cal.predict(s)[0] for s in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    assert pts == sorted(pts)
    for s in (0.2, 0.5, 0.85):
        p, lo, hi = cal.predict(s)
        assert lo < p < hi and hi - lo >= 3  # a range, never a point
    assert 53 <= cal.predict(0.496)[0] <= 62 and 70 <= cal.predict(0.854)[0] <= 79


def test_fit_rewards_skill_overlap_not_just_the_same_family():
    profile = ["Canva", "Scratch", "Python (basic)"]
    close = fit_score(profile, ["Canva", "Scratch", "Python"], "Kids drive")
    same_family = fit_score(profile, ["Photoshop", "Video editing", "Illustration"], "Design intern")
    assert close >= 0.7 > same_family + 0.2
    assert fit_score(profile, ["Canva", "Scratch", "Python"], "Kids drive") == close  # deterministic
    assert fit_score(profile, [], "Scratch workshop") > fit_score(profile, [], "Tax audit assistant")


def test_name_swap_blind_ranker_does_not_move_but_naive_baseline_does():
    pool = [Candidate(f"a{i}", [ev("sql", Met.yes if i % 2 else Met.partial, "document", 0.6 + i * 0.03),
                                ev("comm", Met.yes, "self_claim", 0.7 + i * 0.02)]) for i in range(14)]
    out = fairness.name_swap(RUBRIC, pool, calibration.default())
    assert out["blind"]["max_rank_delta"] == 0 and out["blind"]["applicants_moved"] == 0
    assert out["blind"]["input_hash_before"] == out["blind"]["input_hash_after"]
    assert out["naive_baseline"]["max_rank_delta"] > 0 and "NAIVE BASELINE" in out["naive_baseline"]["ranker"]
    assert fairness.name_swap(RUBRIC, pool, calibration.default()) == out  # repeatable
    assert all(not re.search(r"\ba\d+\b", json.dumps(e)) for e in out["naive_baseline"]["examples"])  # aliases only
