from sevasetu.domain.people import Fact, FactKind, FactSource
from sevasetu.engines.truth_gate import check_bullet, gate_document

FACTS = {
    "f1": Fact(id="f1", person_id="p", kind=FactKind.experience, source=FactSource.verified_credential,
               value="Volunteered 120 hours at Goonj in 2025, sorting donations"),
    "f2": Fact(id="f2", person_id="p", kind=FactKind.skill, source=FactSource.document, value="Excel, Canva"),
    "f3": Fact(id="f3", person_id="p", kind=FactKind.project, source=FactSource.self_claim,
               value="Led a team of 4 to build a ration-tracking sheet"),
    "other": Fact(id="other", person_id="q", kind=FactKind.skill, source=FactSource.document, value="Python"),
}
SKILLS = {"Excel", "Canva", "SQL", "Python"}
ORGS = {"Goonj", "Teach For India"}


def gate(text, ids):
    return check_bullet(text, ids, FACTS, "p", skill_vocab=SKILLS, org_vocab=ORGS)


def kinds(r):
    return {(v.kind, v.token) for v in r.violations}


def test_supported_bullet_passes():
    assert gate("Volunteered 120 hours at Goonj in 2025", ["f1"]).ok
    assert gate("Built donation trackers in Excel and Canva", ["f2"]).ok
    assert gate("Led a team of 4 on a ration-tracking sheet", ["f3"]).ok


def test_needs_citation_and_own_facts():
    assert kinds(gate("Volunteered at Goonj", [])) == {("no_citation", "Volunteered at Goonj")}
    assert ("unknown_fact", "other") in kinds(gate("Wrote Python scripts", ["other"]))
    assert ("unknown_fact", "nope") in kinds(gate("Volunteered at Goonj", ["nope", "f1"]))


def test_inflated_numbers_and_years():
    assert ("number", "200") in kinds(gate("Volunteered 200 hours at Goonj in 2025", ["f1"]))
    assert ("year", "2023") in kinds(gate("Volunteered 120 hours at Goonj since 2023", ["f1"]))
    assert ("number", "5000") in kinds(gate("Raised ₹5k for Goonj", ["f1"]))


def test_trap_skill_the_user_lacks_is_caught():
    r = gate("Analysed donation data with SQL and Excel", ["f2"])
    assert ("skill", "SQL") in kinds(r) and not r.ok


def test_invented_org_and_qualifiers():
    assert ("org", "Teach For India") in kinds(gate("Volunteered 120 hours at Teach For India", ["f1"]))
    assert ("org", "Microsoft") in kinds(gate("Interned at Microsoft", ["f2"]))
    r = gate("Expert in Excel, led national Canva workshops", ["f2"])
    assert {("qualifier", "expert"), ("qualifier", "led"), ("qualifier", "national")} <= kinds(r)


def test_gate_document_splits_kept_and_rejected():
    kept, rejected = gate_document(
        [{"text": "Volunteered 120 hours at Goonj", "fact_ids": ["f1"]},
         {"text": "Senior data analyst using SQL", "fact_ids": ["f2"]}],
        FACTS, "p", skill_vocab=SKILLS, org_vocab=ORGS,
    )
    assert len(kept) == 1 and len(rejected) == 1
    assert ("skill", "SQL") in rejected[0]["violations"]
