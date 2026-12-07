import numpy as np
import pytest

from sevasetu.domain.ranking import Criterion, CriterionKind, Evidence, Met, Rubric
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
