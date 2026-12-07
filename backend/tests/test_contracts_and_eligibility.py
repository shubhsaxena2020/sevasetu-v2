from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from sevasetu.domain.eligibility import can_apply, tier
from sevasetu.domain.opportunity import Apply, ApplyMode, Lane, Opportunity, Org, OppType, Source
from sevasetu.domain.people import AadhaarCheck, Consent, ConsentStatus, Person, Tier

TODAY = date(2026, 12, 8)


def opp(type_=OppType.volunteering, min_age=15, lane=Lane.native, mode=ApplyMode.native, hazardous=False):
    return Opportunity(
        id="o1", type=type_, lane=lane, source=Source(id="native"), title="t",
        org=Org(id="org1", name="Org"), min_age=min_age, apply=Apply(mode=mode), hazardous=hazardous,
    )


def consent(status, teen_id="teen"):
    return Consent(id="c1", teen_id=teen_id, status=status, requested_at=datetime.now(UTC))


teen = Person(id="teen", dob=date(2010, 6, 1))  # 16
adult = Person(id="adult", dob=date(2004, 1, 1))  # 22
kid = Person(id="kid", dob=date(2013, 1, 1))  # 13


def test_hazardous_work_must_be_18_plus():
    with pytest.raises(ValidationError):
        opp(OppType.job, min_age=15, hazardous=True)
    assert opp(OppType.job, min_age=18, hazardous=True).min_age == 18
    # non-hazardous jobs and internships may be open to 15+
    assert opp(OppType.job, min_age=15).min_age == 15
    assert opp(OppType.internship, min_age=15).min_age == 15


def test_min_age_only_15_or_18():
    with pytest.raises(ValidationError):
        opp(min_age=16)


def test_external_lanes_cannot_take_native_applications():
    with pytest.raises(ValidationError):
        opp(lane=Lane.licensed, mode=ApplyMode.native)
    assert opp(lane=Lane.licensed, mode=ApplyMode.external).lane == Lane.licensed


def test_tiers():
    assert tier(kid, TODAY) is None
    assert tier(teen, TODAY) is Tier.teen
    assert tier(adult, TODAY) is Tier.adult
    # birthday boundary: turns 18 exactly today
    assert tier(Person(id="b", dob=date(2008, 12, 8)), TODAY) is Tier.adult
    assert tier(Person(id="b", dob=date(2008, 12, 9)), TODAY) is Tier.teen


def test_teen_needs_approved_parent_consent():
    assert can_apply(teen, opp(), TODAY) == (False, "waiting_for_parent")
    assert can_apply(teen, opp(), TODAY, consent(ConsentStatus.pending)) == (False, "waiting_for_parent")
    assert can_apply(teen, opp(), TODAY, consent(ConsentStatus.withdrawn))[0] is False
    assert can_apply(teen, opp(), TODAY, consent(ConsentStatus.approved, teen_id="someone_else"))[0] is False
    assert can_apply(teen, opp(), TODAY, consent(ConsentStatus.approved)) == (True, "ok")


def test_teen_with_consent_has_normal_access():
    ok = consent(ConsentStatus.approved)
    for t in OppType:
        assert can_apply(teen, opp(t), TODAY, ok) == (True, "ok")
    # only the law (hazardous) or the poster's own 18+ rule can block them
    assert can_apply(teen, opp(OppType.job, 18, hazardous=True), TODAY, ok) == (False, "age_18_plus")
    assert can_apply(teen, opp(OppType.job, 18), TODAY, ok) == (False, "age_18_plus")


def test_adult_and_under_15():
    assert can_apply(adult, opp(OppType.job, 18), TODAY) == (True, "ok")
    assert can_apply(kid, opp(), TODAY) == (False, "under_15")


def test_aadhaar_check_never_holds_full_number():
    AadhaarCheck(masked_number="XXXX-XXXX-1234", dob=date(1980, 1, 1), signature_valid=True, payload_hash="h")
    with pytest.raises(ValidationError):
        AadhaarCheck(masked_number="1234-5678-9012", dob=date(1980, 1, 1), signature_valid=True, payload_hash="h")
