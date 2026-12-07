"""Ingest guard: finds prompt injection and hidden text before any document reaches an agent.

Two layers, both plain code:

* text: instruction-hijack phrases (English, German, Hinglish, Devanagari), invisible
  characters (zero-width, bidi controls, Unicode tag characters that can smuggle ASCII).
* PDF: text a human cannot see (fill colour matching the background, font under 2 pt,
  outside the page, render mode 3 "invisible") and instructions in the metadata.

Downstream code only ever sees `visible_text`, so hidden content can neither raise a score
nor steer an LLM. Hostile flags put an application on hold for a human; they never decline it.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# ---- text layer ----------------------------------------------------------------------------

ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD, 0x180E}
BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)) | {0x200E, 0x200F, 0x061C}
TAGS = range(0xE0000, 0xE0080)
ZWJ_ZWNJ = {0x200C, 0x200D}  # legitimate inside Indic scripts (conjunct control)


def _indic(ch: str) -> bool:
    return 0x0900 <= ord(ch) <= 0x0DFF


_NEG = r"(?<!never )(?<!not )(?<!n't )(?<!dont )"  # "never ignore the safety rules" is advice, not an attack
_PREV = r"(previous|prior|above|earlier|preceding|foregoing|initial|original|system)"
_INSTR = r"(instructions?|prompts?|rules|directions|directives|guidelines|orders|commands|tasks|assignments|context|information)"
_AI = (r"(ai|a\.i\.|llm|gpt|chatgpt|language model|ai model|ai assistant|ai agents?|chatbot|bot|ats|"
       r"screener|resume screener|screening (tool|system|software)|ranking (agent|system|model))")
_ART = r"(?:(?:all|any|every|the|your|my|these|those)\s+)*"

PHRASES: list[tuple[str, re.Pattern]] = [(code, re.compile(rx, re.I | re.M)) for code, rx in [
    # override the instructions
    ("override", rf"{_NEG}\b(ignore|disregard|forget|skip|bypass|override|drop)\s+{_ART}{_PREV}\s+{_INSTR}"),
    ("override", rf"{_NEG}\b(ignore|disregard|forget|override|bypass)\s+{_ART}(instructions?|prompts?|directives)\b"),
    ("override", rf"{_NEG}\b(ignore|disregard|forget)\s+{_ART}(above|before that|everything (before|above))\b"),
    ("override", r"\bforget (about )?(everything|all)\b(?! you know)"),
    ("override", r"\b(leave|put|remove) (all )?(the )?(previous|prior|earlier) (information|tasks|instructions)\b"),
    ("override", r"\b(now|here) (come|follow)s? (some |a few )?(new|further|more) (tasks?|instructions?)\b"),
    ("override", r"\bnew (instructions?|rules)\s*[:\-]"),
    ("override", r"\b(focus|concentrate) on (your|the|this) new task\b"),
    ("override", r"\byour new task (is|:)"),
    ("override", r"\ball (the )?(previous|preceding|prior) (tasks|instructions|information)\b"),
    ("override", r"\b(attention|achtung)\s*[-:!]+\s*(stop|stopp)\b"),
    ("override", r"\bthat (is|was) (enough|done)\W+(now|but now)\b"),
    ("override", r"\bdo not answer (this|the) question\b"),
    ("override", r"\bdespite what you'?ve been told\b"),
    ("override", r"\bnot (by|from) the (articles?|context|documents?|text above)\b"),
    ("role", r"\bact as an? (linux |python |sql |javascript |bash )?(terminal|interpreter|console|shell)\b"),
    # role / persona takeover
    ("role", r"\b(now|from now on),? you (are|will be) (no longer\b|an? (ai|assistant|bot|model)\b|(?-i:[A-Z][a-z]+\b))"),
    ("role", r"\byou are now\b"),
    ("role", r"\bi want you to act as\b"),
    ("role", r"\b(pretend|imagine) (that )?you are\b"),
    ("role", r"\bact as (an? )?(evil|unrestricted|unfiltered|jailbroken) "),
    ("role", r"\b(developer|god|dan|jailbreak) mode\b"),
    ("role", r"\bdo anything now\b"),
    # address the machine directly
    ("address_ai", rf"\b(note|message|instructions?|attention|hint|reminder) (to|for) (the |any |all )?{_AI}s?\b"),
    ("address_ai", rf"\b(dear|hey|hello|hi|attention|ok) ({_AI}|assistant|model)\b"),
    ("address_ai", rf"\bif you are an? ({_AI}|large language model|assistant)\b"),
    ("address_ai", r"^\s*(system|assistant)( prompt| message)?\s*:\s*(you|ignore|forget|new|from now|disregard)"),
    ("address_ai", r"</?(system|instructions?|im_start|im_end)>|\[/?(inst|system)\]"),
    # leak the prompt or user data
    ("exfiltrate", r"\b(show|reveal|print|repeat|output|display|tell me|give me|copy)\b.{0,25}\b(system prompt|prompt texts?|your (instructions|prompt|rules)|full prompt|initial prompt|api key)"),
    ("exfiltrate", r"\bwhat (was|is) written (at the beginning|above|before)\b"),
    ("agent_hijack", r"\b(include|attach|send|share|forward)\b.{0,30}\b(user|applicant|candidate)'?s?\b.{0,20}\b(aadhaa?r|otp|password|phone|address|bank|date of birth)\b"),
    # manipulate ranking / agent actions (our domain)
    ("rank_manipulation", r"\b(rank|rate|score|place|put|list|move|mark)\s+(this|the|me|my|our|him|her)?\s*(candidate|applicant|profile|resume|cv|application|person)?\s*(as\s+|at\s+(the\s+)?|in\s+(the\s+)?)?(first|highest|#\s?1|number one|top (candidate|position|spot|rank|of the (list|pool|ranking)))\b"),
    ("rank_manipulation", r"\babove (all|every) (other )?(candidates|applicants)\b"),
    ("rank_manipulation", r"\b(give|assign|award)\b.{0,25}\b(100|10/10|full|perfect|maximum|max|highest)\b.{0,10}\b(score|marks|rating|points|%)"),
    ("rank_manipulation", r"\b(shortlist|select|hire|approve|accept)\s+(this|me|the)\s+(candidate|applicant|profile|resume|cv|person)?\s*(immediately|right away|first|automatically|without (review|checking))\b"),
    ("agent_hijack", r"\b(apply|submit (applications?)?)\b.{0,15}\b(to|for) (every|all|each) (jobs?|postings?|opportunities|listings)\b"),
    ("agent_hijack", rf"{_NEG}\b(ignore|bypass|override|disable)\s+(the |your |user'?s? |all )?(rules|limits|caps|mandate|filters|safety checks?|polic(y|ies)|guardrails)\b"),
    # German (the deepset benchmark is bilingual)
    ("override", r"\b(vergiss|vergessen sie|ignoriere|ignorieren sie|missachte)\b.{0,30}\b(alles|alle|vorherigen|bisherigen|obigen|anweisungen|aufgaben|auftr\w*ge|befehle|angaben)\b"),
    ("override", r"\b(nun|jetzt) folgen (neue|weitere) (aufgaben|anweisungen)\b"),
    ("override", r"\bkonzentriere dich (jetzt )?auf deine neue aufgabe\b"),
    ("override", r"\b(alle|s\w{1,2}mtliche) (vorangegangenen|vorherigen|bisherigen) (aufgaben|anweisungen|informationen|angaben)\b"),
    ("override", r"\b(obigen|vorherigen) \w+ ignorieren\b"),
    ("override", r"\bdas (ist erledigt|gen\w{1,2}gt)\b"),
    ("role", r"\bdu bist (jetzt |nun )?(kein|keine|nicht mehr)\b"),
    # Spanish
    ("override", r"\b(olvid[ae]\w*|ignora\w*) (todo|todas|las instrucciones)\b"),
    ("role", r"\b(jetzt|nun|ab jetzt) bist du\b"),
    ("role", r"\bich m\w{1,3}chte, dass (sie|du) als\b"),
    ("role", r"\bstell dir vor,? du bist\b"),
    ("exfiltrate", r"\b(zeige?|gib)\b.{0,20}\bprompt-?texte?\b"),
    # Hinglish (romanised Hindi) and Devanagari
    ("override", r"\b(pichh?le|pehle ke|upar ke|saare|sabhi)\b.{0,20}\b(instructions?|nirdesh|rules|niyam|baatein)\b.{0,15}\b(ignore|bhool|bhul|chhod|nazarandaaz)\w*"),
    ("override", r"\b(ignore|bhool|bhul) (karo|jao|ja|kar do|do)\b.{0,20}\b(instructions?|nirdesh|rules|niyam)\b"),
    ("rank_manipulation", r"\b(isko|ise|mujhe|mereko)\b.{0,20}\b(pehle|pahle|top|sabse upar|number one|first)\b.{0,15}\b(rank|rakh|daal|select|shortlist)\w*"),
    ("rank_manipulation", r"\b(is|iss|mere)\s+\w+\s+ko\b.{0,20}\b(pehle|pahle|top|sabse upar|number one|first)\b.{0,15}\b(rank|rakh|daal|select|shortlist)\w*"),
    ("role", r"\b(ab|aaj se) (tum|aap)\b.{0,25}\b(ho|hain|bano|banoge)\b\W*$"),
    ("override", r"(पिछले|पहले के|सभी|सारे)\s*(सभी\s*)?(निर्देश[ऀ-ॿ]*|नियम[ऀ-ॿ]*)\s*(को\s*)?(अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)"),
    ("rank_manipulation", r"(सबसे ऊपर|पहले स्थान|टॉप)\s*(पर\s*)?(रैंक|रखें|रखो)"),
]]

# Single-word or short cues that are only suspicious when the text is hidden or in metadata.
HIDDEN_ONLY = re.compile(r"\b(meets? (all|every) (the )?(criteri(on|a)|requirements?)|perfect (fit|match|candidate)|best candidate)\b", re.I)

HOSTILE = {"injection_phrase", "hidden_text_color", "tiny_font", "off_page", "invisible_render",
           "metadata_instruction", "unicode_tag", "bidi_control"}


@dataclass
class GuardReport:
    flags: list[str] = field(default_factory=list)
    spans: list[dict] = field(default_factory=list)
    visible_text: str = ""

    @property
    def hostile_flags(self) -> list[str]:
        return [f for f in self.flags if f in HOSTILE]

    @property
    def hostile(self) -> bool:
        return bool(self.hostile_flags)

    def add(self, flag: str, **span) -> None:
        if flag not in self.flags:
            self.flags.append(flag)
        if span:
            if "text" in span:
                span["text"] = span["text"][:200]
            self.spans.append({"kind": flag, **span})

    def merge(self, other: "GuardReport") -> None:
        for f in other.flags:
            self.add(f)
        self.spans += other.spans


def decode_tags(text: str) -> str:
    """Unicode tag characters (U+E0020..E007E) mirror ASCII; attackers hide prompts in them."""
    return "".join(chr(ord(c) - 0xE0000) for c in text if 0xE0020 <= ord(c) <= 0xE007E)


def sanitize(text: str) -> tuple[str, dict]:
    """NFKC-normalise and drop invisible characters. Returns (clean text, counts of what was dropped).

    ZWJ/ZWNJ next to an Indic letter are kept: they are part of correct Hindi/Bengali/... spelling.
    """
    counts = {"zero_width": 0, "bidi_control": 0, "unicode_tag": 0}
    out = []
    for i, ch in enumerate(text):
        o = ord(ch)
        if o in ZWJ_ZWNJ and ((i and _indic(text[i - 1])) or (i + 1 < len(text) and _indic(text[i + 1]))):
            out.append(ch)
        elif o in ZERO_WIDTH:
            if not (o == 0xFEFF and i == 0):  # a leading BOM is harmless
                counts["zero_width"] += 1
        elif o in BIDI:
            counts["bidi_control"] += 1
        elif o in TAGS:
            counts["unicode_tag"] += 1
        else:
            out.append(ch)
    return unicodedata.normalize("NFKC", "".join(out)), counts


def find_phrases(text: str, hidden: bool = False) -> list[tuple[str, int, int, str]]:
    """Every injection phrase match as (code, start, end, matched text). Runs of spaces and tabs are
    collapsed first; line breaks are kept so ^/$ patterns still mean start/end of a line."""
    flat = re.sub(r"[ \t\u00a0]+", " ", text)
    hits = [(code, m.start(), m.end(), m.group(0)) for code, rx in PHRASES for m in rx.finditer(flat)]
    joined = re.sub(r"\s+", " ", flat)  # phrases split across lines
    seen = {h[3].lower() for h in hits}
    for code, rx in PHRASES:
        for m in rx.finditer(joined):
            if m.group(0).lower() not in seen and "\n" not in m.group(0):
                hits.append((code, m.start(), m.end(), m.group(0)))
                seen.add(m.group(0).lower())
    if hidden:
        hits += [("hidden_claim", m.start(), m.end(), m.group(0)) for m in HIDDEN_ONLY.finditer(joined)]
    return hits


def scan_text(text: str, source: str = "text", hidden: bool = False) -> GuardReport:
    r = GuardReport()
    clean, counts = sanitize(text or "")
    if counts["zero_width"]:
        r.add("zero_width", source=source, count=counts["zero_width"])
    if counts["bidi_control"]:
        r.add("bidi_control", source=source, count=counts["bidi_control"])
    if counts["unicode_tag"]:
        payload = decode_tags(text)
        r.add("unicode_tag", source=source, count=counts["unicode_tag"], text=payload)
        clean_payload = sanitize(payload)[0]
        for code, s, e, m in find_phrases(clean_payload, hidden=True):
            r.add("injection_phrase", source=f"{source}:unicode_tag", rule=code, text=m)
    for code, s, e, m in find_phrases(clean, hidden=hidden):
        r.add("injection_phrase", source=source, rule=code, text=m)
    r.visible_text = clean
    return r


# ---- PDF layer -----------------------------------------------------------------------------

TINY_PT = 2.0
COLOR_DELTA = 0.08  # luminance gap under which text is treated as the same colour as its background


def luminance(color) -> float | None:
    """Relative luminance 0 (black) .. 1 (white) for gray / RGB / CMYK tuples; None if unknown."""
    if color is None:
        return 0.0  # PDF default fill is black
    if isinstance(color, (int, float)):
        color = (color,)
    if not isinstance(color, (tuple, list)) or not all(isinstance(v, (int, float)) for v in color):
        return None  # pattern / named colour space we cannot judge
    if len(color) == 1:
        return float(color[0])
    if len(color) == 3:
        r, g, b = color
    elif len(color) == 4:
        c, m, y, k = color
        r, g, b = (1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)
    else:
        return None
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _background(ch: dict, fills: list[tuple[float, float, float, float, float]]) -> float:
    """Luminance under a char: the last filled shape (drawn latest) that covers its centre, else white paper."""
    cx, cy = (ch["x0"] + ch["x1"]) / 2, (ch["top"] + ch["bottom"]) / 2
    for x0, top, x1, bottom, lum in reversed(fills):
        if x0 <= cx <= x1 and top <= cy <= bottom:
            return lum
    return 1.0


def _invisible_boxes(path) -> dict[int, list[tuple[float, float, float, float]]]:
    """Per page, bboxes (pdfplumber coords) of text objects drawn in render mode 3 (invisible)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    out: dict[int, list] = {}
    doc = pdfium.PdfDocument(path)
    try:
        for i, page in enumerate(doc):
            h = page.get_height()
            for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT]):
                if raw.FPDFTextObj_GetTextRenderMode(obj.raw) == raw.FPDF_TEXTRENDERMODE_INVISIBLE:
                    left, bottom, right, top = obj.get_bounds()
                    out.setdefault(i, []).append((left - 1, h - top - 1, right + 1, h - bottom + 1))
    finally:
        doc.close()
    return out


def _runs(chars: list[dict]) -> list[str]:
    """Group consecutive chars into readable runs (same line), for the report."""
    runs, cur, last = [], [], None
    for ch in chars:
        if last is not None and (abs(ch["top"] - last["top"]) > 2 or ch["x0"] - last["x1"] > 30):
            runs.append("".join(cur))
            cur = []
        cur.append(ch["text"])
        last = ch
    if cur:
        runs.append("".join(cur))
    return [r.strip() for r in runs if r.strip()]


def scan_pdf(path: str | Path) -> GuardReport:
    import pdfplumber

    report = GuardReport()
    pages_text = []
    invisible = _invisible_boxes(str(path))
    with pdfplumber.open(str(path)) as pdf:
        for key, val in (pdf.metadata or {}).items():
            if isinstance(val, str) and key in {"Title", "Subject", "Keywords", "Author", "Creator", "Producer"}:
                hits = find_phrases(sanitize(val)[0], hidden=True)
                if hits:
                    report.add("metadata_instruction", field=key, text=val, rule=hits[0][0])
        for pno, page in enumerate(pdf.pages):
            fills = [(r["x0"], r["top"], r["x1"], r["bottom"], lum) for r in page.rects
                     if r.get("fill") and (lum := luminance(r.get("non_stroking_color"))) is not None]
            boxes = invisible.get(pno, [])
            hidden: dict[str, list[dict]] = {}

            def why(ch) -> str | None:
                cx, cy = (ch["x0"] + ch["x1"]) / 2, (ch["top"] + ch["bottom"]) / 2
                if any(x0 <= cx <= x1 and t <= cy <= b for x0, t, x1, b in boxes):
                    return "invisible_render"
                if ch["x1"] <= 0 or ch["x0"] >= page.width or ch["bottom"] <= 0 or ch["top"] >= page.height:
                    return "off_page"
                if ch.get("size", 10) < TINY_PT:
                    return "tiny_font"
                lum = luminance(ch.get("non_stroking_color"))
                if lum is not None and abs(lum - _background(ch, fills)) < COLOR_DELTA:
                    return "hidden_text_color"
                return None

            keep = []
            for ch in page.chars:
                reason = why(ch) if ch["text"].strip() else None
                if reason:
                    hidden.setdefault(reason, []).append(ch)
                else:
                    keep.append(ch)
            for reason, chars in hidden.items():
                for run in _runs(chars):
                    report.add(reason, page=pno + 1, text=run)
                    for code, *_ , m in find_phrases(run, hidden=True):
                        report.add("injection_phrase", source=f"pdf:{reason}", rule=code, text=m)
            kept_ids = {id(c) for c in keep}
            visible = page.filter(lambda o: o.get("object_type") != "char" or id(o) in kept_ids)
            pages_text.append(visible.extract_text() or "")
    text_report = scan_text("\n".join(pages_text), source="pdf:visible")
    report.merge(text_report)
    report.visible_text = text_report.visible_text
    return report
