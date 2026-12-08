"""Unpaid-labour check: a company posting an unpaid "volunteer" project that is really regular commercial work.

Pure rules, each with a plain reason. NGOs and government bodies are never flagged (volunteering for them is
the normal case); paid and stipend projects are never flagged here either.
"""

import re

from sevasetu.domain.project import PayKind, PosterKind

EXEMPT_KINDS = {PosterKind.ngo.value, PosterKind.government.value}

RULES: list[tuple[str, re.Pattern]] = [
    ("Asks for work on the company's own product, website or app.", re.compile(
        r"\b(build|develop|design|code|create|make|maintain|fix)\b.{0,40}\b(our|the company'?s|my|company)\b.{0,25}"
        r"\b(website|web ?site|app|application|product|platform|software|store|portal|landing page|saas)\b", re.I)),
    ("Marketing or social media work for a business.", re.compile(
        r"\b(marketing|social media|seo|ad campaigns?|brand promotion|promote (our|the) (brand|product|business)|"
        r"content (creation|writing) for (our|the) (brand|company|business))\b", re.I)),
    ("Sales, lead generation or customer outreach for a business.", re.compile(
        r"\b(sales|lead generation|generate leads|cold (calling|calls|emails?)|telecalling|telemarketing|business "
        r"development|customer acquisition|sell (our|the) products?)\b", re.I)),
    ("Data entry or back-office work for clients or the business.", re.compile(
        r"\b(data entry|back[- ]office|bookkeeping|invoice processing|lead lists?|client (data|records|work))\b", re.I)),
    ("An ongoing role with no end date, which is a job, not a project.", re.compile(
        r"\b(ongoing|long[- ]term|permanent|full[- ]time|part[- ]time|day[- ]to[- ]day|daily operations|"
        r"open[- ]ended|until further notice|no end date)\b", re.I)),
    ("Uses internship or job wording, but is unpaid.", re.compile(
        r"\b(intern|internship|trainee|apprentice|junior (developer|designer|analyst)|work experience role|job)\b", re.I)),
]
SKILL_FLAGS = {"sales", "lead generation", "seo", "digital marketing", "telecalling", "data entry"}


def check(title: str, description: str, poster_kind: str, pay_kind: str, skills: list[str] | None = None) -> list[str]:
    """Human reasons this looks like unpaid regular commercial work; empty list when fine."""
    if pay_kind != PayKind.unpaid.value or poster_kind in EXEMPT_KINDS:
        return []
    text = f"{title}\n{description}"
    reasons = [why for why, rx in RULES if rx.search(text)]
    if not reasons:
        hit = sorted(s for s in (skills or []) if s.strip().lower() in SKILL_FLAGS)
        if hit:
            reasons.append(f"Needs commercial skills ({', '.join(hit)}) for an unpaid project.")
    return reasons
