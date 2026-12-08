"""Unpaid-labour check: pure rules."""

import pytest

from sevasetu.engines.labour import check


@pytest.mark.parametrize("title,desc", [
    ("Build our company website", "We need someone to build our website and landing page. No pay, good for your CV."),
    ("Social media marketing volunteer", "Run social media marketing and ad campaigns for our brand."),
    ("Sales and lead generation", "Cold calling and lead generation for our startup."),
    ("Data entry help", "Data entry of client records into our CRM."),
    ("Marketing intern", "Unpaid internship, ongoing, 20 hours per week."),
    ("Develop our app", "Code the company's mobile app: React Native developer needed."),
])
def test_company_unpaid_commercial_work_is_flagged(title, desc):
    assert check(title, desc, "company", "unpaid", []) != []


@pytest.mark.parametrize("kind", ["institution", "individual"])
def test_non_ngo_non_government_posters_are_checked(kind):
    assert check("Build our website", "Build our website for free.", kind, "unpaid") != []


@pytest.mark.parametrize("kind", ["ngo", "government"])
def test_ngo_and_government_unpaid_projects_are_never_flagged(kind):
    assert check("Build our website", "Build our website and run our social media marketing, ongoing.", kind,
                 "unpaid", ["SEO", "sales"]) == []


@pytest.mark.parametrize("pay", ["stipend", "paid"])
def test_paid_and_stipend_projects_are_not_flagged(pay):
    assert check("Build our company website", "Build our website.", "company", pay) == []


def test_company_community_project_is_fine():
    assert check("Teach basic computers at a village school", "Two Saturdays, teach MS Word to class 8 students.",
                 "company", "unpaid", ["Teaching"]) == []
    assert check("Beach clean-up day", "Join our CSR clean-up drive on 14 Jan.", "company", "unpaid") == []


def test_commercial_skills_alone_are_flagged():
    r = check("Help us", "A small task.", "company", "unpaid", ["Lead Generation"])
    assert len(r) == 1 and "commercial skills" in r[0]
