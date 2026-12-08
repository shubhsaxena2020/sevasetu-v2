"""Resume parse for the judge demo: PDF -> guard -> layout blocks -> facts with source boxes -> matches.

Order matters: the ingest guard runs first, and only its visible text ever reaches the model or the
rules. Each block is one text line with its page and box, so the UI can light up the line a fact
came from. Facts are self claims (a resume is not a verified document). The LLM extracts, then plain
code grounds every fact in the blocks it cites; with no model the rule-based extractor does the job
alone. Weird PDFs raise ResumeError with a friendly message and never a stack trace.
"""

import os
import re
import tempfile
import time
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, Field

from sevasetu.domain.opportunity import Opportunity
from sevasetu.domain.people import FactKind
from sevasetu.engines import guard
from sevasetu.llm import LLM, LLMError, Prompt, register
from sevasetu.taxonomy import FAMILIES, families_of, vector

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PAGES = 6
MAX_BLOCKS = 400
MAX_FACTS = 40

FACTS_PROMPT = register(Prompt(
    name="resume.facts",
    version=1,
    system=("You read a resume given as numbered text lines and extract facts about the applicant: skills, "
            "education, projects, experience, credentials, hours. One short fact per item, copied or lightly "
            "condensed from the lines, citing the line ids it came from. Never invent anything. Skip names, "
            "emails, phone numbers, addresses, age, gender, caste and photos."),
    user="Resume lines ([id] text):\n{lines}",
))


class ResumeError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class FactOut(BaseModel):
    kind: FactKind
    value: str
    block_ids: list[int] = Field(default_factory=list)


class FactsAnswer(BaseModel):
    facts: list[FactOut]


@dataclass
class Block:
    id: int
    page: int
    bbox: tuple[float, float, float, float]  # x0, top, x1, bottom in PDF points
    text: str
    page_w: float
    page_h: float

    def view(self) -> dict:
        return {"id": self.id, "page": self.page, "bbox": [round(v, 1) for v in self.bbox], "text": self.text,
                "page_width": round(self.page_w, 1), "page_height": round(self.page_h, 1)}


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


# ---- blocks ----------------------------------------------------------------------------------

def blocks_of(path: str, report: guard.GuardReport) -> list[Block]:
    import pdfplumber

    # the guard drops spaces from hidden runs, so compare with spaces removed
    hidden = [re.sub(r"\s+", "", s["text"]).lower() for s in report.spans if s.get("text")
              and s["kind"] in guard.HOSTILE and s["kind"] not in ("injection_phrase", "metadata_instruction")]
    hidden_rx = [re.compile(r"\s*".join(map(re.escape, h)), re.I) for h in hidden if h]
    out: list[Block] = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages[:MAX_PAGES], start=1):
            for ln in page.extract_text_lines(layout=False, strip=True, return_chars=False):
                text = _norm(ln["text"])
                for rx in hidden_rx:  # text the guard found hidden never becomes a block
                    text = _norm(rx.sub(" ", text))
                squashed = re.sub(r"\s+", "", text).lower()
                if not text or (len(squashed) > 3 and any(squashed in h for h in hidden)):
                    continue
                out.append(Block(len(out), pno, (float(ln["x0"]), float(ln["top"]), float(ln["x1"]),
                                                 float(ln["bottom"])), ln["text"].strip(), float(page.width),
                                 float(page.height)))
                if len(out) >= MAX_BLOCKS:
                    return out
    return out


# ---- facts -------------------------------------------------------------------------------------

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{8,}\d)(?!\d)")
_STOP = {"app", "care", "child", "event", "art", "computer", "science", "account", "language", "analysis", "data",
         "web", "ml", "ai", "hr", "ui", "ux", "api", "git", "node", "head"}  # too generic or ambiguous alone
_KEYS = sorted({k for kws in FAMILIES.values() for k in kws if k not in _STOP and len(k) >= 3}, key=len, reverse=True)
_KEY_RX = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in _KEYS) + r")(?!\w)", re.I)
_EDU = re.compile(r"\b(class\s?\d+|b\.?tech|b\.?sc|b\.?a|b\.?com|m\.?tech|mba|diploma|degree|university|college|"
                  r"school|12th|10th|cbse|icse|graduat\w+)\b", re.I)
_EXP = re.compile(r"\b(intern(ship)?|volunteer\w*|worked|experience|managed|assisted|taught|tutor\w*|freelanc\w+)\b", re.I)
_PROJ = re.compile(r"\b(project|built|designed|developed|created|made|launched|organi[sz]ed|won|hackathon)\b", re.I)
_CRED = re.compile(r"\b(certificat\w+|certified|course|award|scholarship|badge)\b", re.I)
_HOURS = re.compile(r"\b\d+\s*(hours|hrs)\b", re.I)


def _is_heading(t: str) -> bool:
    return len(t) < 28 and (t.isupper() or t.endswith(":")) and len(t.split()) <= 3


def rule_facts(blocks: list[Block]) -> list[dict]:
    """Skills by taxonomy keyword, other lines by simple cues. PII lines are skipped."""
    out, seen = [], set()

    def add(kind, value, b, conf):
        k = (kind, value.lower())
        if k not in seen and len(out) < MAX_FACTS:
            seen.add(k)
            out.append({"kind": kind, "value": value, "block_ids": [b.id], "confidence": conf})

    for b in blocks:
        t = b.text
        if EMAIL.search(t) or PHONE.search(t) or _is_heading(t):
            continue
        for m in _KEY_RX.finditer(t):
            add("skill", m.group(1) if m.group(1).isupper() else m.group(1).title(), b, 0.6)
        if len(t) < 12:
            continue
        if _HOURS.search(t):
            add("hours", t[:200], b, 0.5)
        elif _CRED.search(t):
            add("credential", t[:200], b, 0.5)
        elif _EDU.search(t):
            add("education", t[:200], b, 0.55)
        elif _PROJ.search(t):
            add("project", t[:200], b, 0.5)
        elif _EXP.search(t):
            add("experience", t[:200], b, 0.5)
    return out


def _redact(t: str) -> str:
    return PHONE.sub("[phone]", EMAIL.sub("[email]", t))


def llm_facts(llm: LLM, blocks: list[Block]) -> tuple[list[dict], list[str], dict]:
    """Model extraction, grounded: a fact survives only if its words really sit in the lines it cites."""
    lines = "\n".join(f"[{b.id}] {_redact(b.text)}" for b in blocks)
    res = llm.complete_json(FACTS_PROMPT, FactsAnswer, untrusted={"lines": lines})
    by_id = {b.id: b for b in blocks}
    out, issues = [], []
    for f in res.parsed.facts[:MAX_FACTS]:
        cited = [by_id[i] for i in f.block_ids if i in by_id]
        text = _norm(" ".join(b.text for b in cited))
        words = [w for w in re.findall(r"\w+", f.value.lower()) if len(w) > 3]
        if not cited or not words or sum(w in text for w in words) / len(words) < 0.7:
            issues.append(f"ungrounded:{f.value[:40]}")
            continue
        out.append({"kind": f.kind.value, "value": f.value.strip(), "block_ids": [b.id for b in cited],
                    "confidence": 0.7})
    meta = {"calls": 0 if res.cached else 1, "cached": res.cached, "tokens": res.tokens_in + res.tokens_out,
            "latency_ms": res.latency_ms, "cost_inr": res.cost_inr, "guard_flags": res.guard_flags}
    return out, issues, meta


# ---- matches -------------------------------------------------------------------------------------

def match(skills: list[str], opps: list[Opportunity], limit: int = 5) -> list[dict]:
    uvec = vector(skills)
    blob = " ".join(skills).lower()
    scored = []
    for o in opps:
        fit = float(np.dot(uvec, vector(list(o.skills) + [o.title])))
        if fit <= 0:
            continue
        cluster = o.dedup_cluster_id or o.id
        scored.append((-fit, o.id, cluster, o))
    scored.sort(key=lambda t: t[:2])
    seen, out = set(), []
    for negfit, _, cluster, o in scored:
        if cluster in seen:
            continue
        seen.add(cluster)
        out.append({"opportunity_id": o.id, "title": o.title, "type": o.type.value, "org": o.org.name,
                    "fit": round(-negfit, 3), "apply_mode": o.apply.mode.value, "apply_url": o.apply.url,
                    "matched_skills": [s for s in o.skills if s.lower() in blob],
                    "missing_skills": [s for s in o.skills if s.lower() not in blob]})
        if len(out) == limit:
            break
    return out


# ---- the whole thing -------------------------------------------------------------------------------

def parse(data: bytes, llm: LLM | None, opps: list[Opportunity]) -> dict:
    t0 = time.perf_counter()
    if not data:
        raise ResumeError(422, "empty_file", "That file is empty. Please choose your resume PDF.")
    if len(data) > MAX_PDF_BYTES:
        raise ResumeError(413, "too_large", "That PDF is larger than 5 MB. Please upload a smaller one.")
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise ResumeError(415, "not_pdf", "That does not look like a PDF. Please upload your resume as a PDF.")
    fd, path = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            report = guard.scan_pdf(path)
            blocks = blocks_of(path, report)
        except Exception as e:  # corrupt, encrypted, truncated, odd encodings: friendly error, never a 500
            raise ResumeError(422, "unreadable_pdf", "We could not read that PDF (it may be damaged or "
                                                     "password-protected). Try exporting it again as a PDF.") from e
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    if not blocks:
        raise ResumeError(422, "no_text", "This PDF has no selectable text (it may be a scan or a photo). "
                                          "Please upload a PDF exported from a document or paste your details.")
    facts, path_used, reason, issues = [], "rules", "no_llm", []
    spend = {"calls": 0, "cached": False, "tokens": 0, "latency_ms": 0, "cost_inr": 0.0}
    if llm is not None:
        try:
            facts, issues, spend = llm_facts(llm, blocks)
            path_used, reason = "llm", "ok"
        except LLMError as e:
            reason = type(e).__name__
    if not facts:
        if path_used == "llm":
            reason = "llm_facts_ungrounded"
        facts, path_used = rule_facts(blocks), "rules"
    by_id = {b.id: b for b in blocks}
    out_facts = []
    for i, f in enumerate(facts, start=1):
        bs = [by_id[j] for j in f["block_ids"]]
        out_facts.append({"id": f"rf-{i}", "kind": f["kind"], "value": f["value"], "source": "self_claim",
                          "confidence": f["confidence"], "evidence_ref": f"resume#p{bs[0].page}:b{bs[0].id}",
                          "boxes": [{"block_id": b.id, "page": b.page, "bbox": [round(v, 1) for v in b.bbox],
                                     "page_width": round(b.page_w, 1), "page_height": round(b.page_h, 1)} for b in bs]})
    skills = [f["value"] for f in out_facts if f["kind"] in ("skill", "project", "experience", "credential")]
    hostile = report.hostile_flags
    total_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "ok": True, "pages": max(b.page for b in blocks), "blocks": [b.view() for b in blocks],
        "facts": out_facts, "matches": match(skills, opps),
        "guard": {"flags": report.flags, "hostile": bool(hostile),
                  "hidden_text": [{"kind": s["kind"], "page": s.get("page"), "text": s.get("text", "")[:200]}
                                  for s in report.spans if s["kind"] in guard.HOSTILE and s.get("text")],
                  "note": ("Hidden or instruction-like text was found. It was ignored and is not in the facts below."
                           if hostile else None)},
        "extraction": {"path": path_used, "reason": reason, "ungrounded_dropped": issues},
        "budget": {"calls": spend["calls"], "cached": spend["cached"], "tokens": spend["tokens"],
                   "latency_ms": spend["latency_ms"] or total_ms, "total_ms": total_ms, "cost_inr": spend["cost_inr"],
                   "path": path_used},
    }
