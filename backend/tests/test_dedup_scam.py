from sevasetu.domain.opportunity import Apply, ApplyMode, Comp, Lane, Location, Opportunity, Org, OppType, Source
from sevasetu.engines.dedup import cluster, content_key
from sevasetu.engines.scam import assess

DESC = ("We are looking for a data analyst intern to clean survey data, build weekly dashboards in Excel "
        "and Google Sheets, and present findings to the programme team every Friday afternoon in Lucknow.")


def opp(i, title="Data Analyst Intern", desc=DESC, org="Acme Foundation", city="Lucknow", verified=False,
        tier=0, comp=None, src="s1"):
    return Opportunity(id=i, type=OppType.internship, lane=Lane.licensed, source=Source(id=src), title=title,
                       org=Org(id=org, name=org, verified=verified, trust_tier=tier), description_md=desc,
                       location=Location(city=city), apply=Apply(mode=ApplyMode.external), comp=comp or Comp())


def test_same_posting_on_two_sources_one_cluster():
    a, b = opp("b-2", src="s1"), opp("a-1", title="data analyst intern!", src="s2")
    assert content_key(a) == content_key(b)
    assert cluster([a, b]) == {"b-2": "a-1", "a-1": "a-1"}


def test_near_duplicate_joins_cluster_and_different_job_does_not():
    # different org spelling, so the exact key differs and MinHash has to find it
    near = opp("n", org="Acme Foundation Trust", desc=DESC.replace("every Friday", "each Friday"))
    assert content_key(near) != content_key(opp("x"))
    other = opp("o", title="Fundraising Intern",
                desc="Help plan our winter donation drive, call donors, and write thank-you notes for supporters.")
    c = cluster([opp("x"), near, other])
    assert c["n"] == c["x"] == "n"
    assert c["o"] == "o"


def test_cluster_is_deterministic():
    ops = [opp(f"id{i}", desc=DESC + (" extra" * (i % 2))) for i in range(6)]
    assert cluster(ops) == cluster(list(reversed(ops)))


def test_clean_posting_high_trust():
    t = assess(opp("c", comp=Comp(min=8000, max=10000, period="month")), benchmark_p50_inr_month=9000)
    assert t.score >= 0.9 and t.reasons == []


def test_each_scam_rule():
    assert "asks_for_fee" in assess(opp("s", desc="Pay ₹499 registration fee to confirm your seat.")).reasons
    assert "asks_for_fee" in assess(opp("s", desc="Security deposit refundable after 3 months.")).reasons
    assert "asks_for_id_or_otp" in assess(opp("s", desc="Send your Aadhaar number and the OTP you receive.")).reasons
    assert "chat_app_only_contact" in assess(opp("s", desc="Contact on WhatsApp only: 9876543210")).reasons
    assert "earn_per_day_pitch" in assess(opp("s", desc="Earn up to ₹3,000 per day, ghar baithe!")).reasons
    assert "urgency_pressure" in assess(opp("s", desc="Limited seats, pay today to join.")).reasons
    assert "free_mail_company" in assess(opp("s", desc="Mail your CV to acme.hr.jobs@gmail.com")).reasons
    t = assess(opp("s", comp=Comp(min=60000, period="month")), benchmark_p50_inr_month=9000)
    assert "pay_far_above_benchmark" in t.reasons


def test_stacked_scam_is_hidden_from_auto_apply_and_verified_org_softens():
    desc = "Pay ₹999 registration fee. Share Aadhaar number. WhatsApp only 9876543210. Limited seats, pay today!"
    bad = assess(opp("s", desc=desc))
    assert bad.score < 0.5 and len(bad.reasons) >= 4
    soft = assess(opp("s", desc="Refundable deposit for the laptop we lend you.", verified=True, tier=2))
    hard = assess(opp("s", desc="Refundable deposit for the laptop we lend you."))
    assert soft.score > hard.score
