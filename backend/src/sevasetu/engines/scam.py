"""Scam Shield, rules layer: each rule lowers trust and adds a stable reason code.

Low trust hides a posting from auto-apply (policy.MIN_TRUST). A classifier is added on top later;
these rules stay as the explainable floor.
"""

import re

from sevasetu.domain.opportunity import Opportunity, Trust
from sevasetu.engines.guard import scan_text

RULES: list[tuple[str, float, re.Pattern]] = [
    ("asks_for_fee", 0.45, re.compile(
        r"registration (fee|charge)|security deposit|joining fee|processing fee|training fee|refundable deposit"
        r"|pay (rs\.?|inr|₹)\s?\d|(₹|rs\.?|inr)\s?\d[\d,]*\s*(to|for) (register|join|apply)|fees? (bharo|jama)", re.I)),
    ("asks_for_id_or_otp", 0.4, re.compile(
        r"\b(aadhaa?r|pan)\s*(card\s*)?(number|no\.?|copy|details)|\botp\b|bank (account|details)|upi pin|cvv", re.I)),
    ("chat_app_only_contact", 0.2, re.compile(
        r"(whatsapp|telegram)\s*(only|par|pe|me|on|at)?\s*[:\-]?\s*(\+?91[\s-]?)?\d{10}|contact (only )?(on|via) (whatsapp|telegram)", re.I)),
    ("earn_per_day_pitch", 0.35, re.compile(
        r"earn\s*(upto|up to)?\s*(₹|rs\.?|inr)\s?\d[\d,]*\s*(per|/|a)\s*(day|hour)|work from home.{0,40}(daily|per day) (income|payment)"
        r"|ghar baithe", re.I)),
    ("urgency_pressure", 0.15, re.compile(
        r"limited seats|pay today|last chance|only \d+ seats|hurry|immediate joining.{0,20}pay", re.I)),
]
FREE_MAIL = re.compile(r"[\w.+-]+@(gmail|yahoo|outlook|hotmail|rediffmail|ymail)\.(com|in|co\.in)", re.I)


def assess(opp: Opportunity, benchmark_p50_inr_month: float | None = None) -> Trust:
    text = f"{opp.title}\n{opp.description_md}"
    trusted_org = opp.org.verified and opp.org.trust_tier >= 2
    soften = 0.5 if trusted_org else 1.0
    score, reasons = 1.0, []
    for code, weight, rx in RULES:
        if rx.search(text):
            score -= weight * soften
            reasons.append(code)
    if not opp.org.verified and FREE_MAIL.search(text):
        score -= 0.15
        reasons.append("free_mail_company")
    if scan_text(text, source="posting").hostile:  # instructions aimed at our agents, not at people
        score -= 0.6  # below MIN_TRUST on its own: hidden from feeds, and policy skips it by rule too
        reasons.append("prompt_injection")
    pay = opp.comp.max or opp.comp.min
    if benchmark_p50_inr_month and pay and opp.comp.period in (None, "month") and pay > 5 * benchmark_p50_inr_month:
        score -= 0.3 * soften
        reasons.append("pay_far_above_benchmark")
    return Trust(score=round(min(max(score, 0.0), 1.0), 2), reasons=reasons)
