#!/usr/bin/env python3
"""Record the SevaSetu v2 backup demo video by driving the real app with Playwright.

Follows docs/DEMO-RUNBOOK.md. Needs the app already running against a freshly reset demo database:

    SEED_DUMP=<path>/seed.dump scripts/demo-reset.sh sevasetu_video
    source scripts/dev-env.sh; export DATABASE_URL="${DATABASE_URL%/*}/sevasetu_video"
    (cd backend && uv run uvicorn sevasetu.api.app:app --port 8020)
    (cd frontend && VITE_API_TARGET=http://127.0.0.1:8020 npm run dev -- --port 5180 --strictPort --bypass-lock)

Then:  python scripts/record_backup_video.py [--base http://localhost:5180] [--out DIR]

Writes DIR/backup-demo.webm (raw), DIR/chapters.txt and DIR/steps.log. Convert to mp4 with ffmpeg afterwards
(the wrapper at the bottom of the docstring in --help shows the command). Re-run demo-reset before every take.
"""
import argparse
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:5180")
ap.add_argument("--out", default="video")
ap.add_argument("--slow", type=float, default=1.0, help="multiply every pause (2.0 = twice as slow)")
args = ap.parse_args()
BASE = args.base.rstrip("/")
OUT = Path(args.out)
OUT.mkdir(parents=True, exist_ok=True)

CURSOR_JS = """
(() => {
  if (window.__cursorInstalled) return; window.__cursorInstalled = true;
  const mk = () => {
    if (document.getElementById('__cur')) return;
    const d = document.createElement('div'); d.id = '__cur';
    d.style.cssText = 'position:fixed;z-index:2147483646;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;'
      + 'background:rgba(255,196,0,.45);border:2px solid #d97706;pointer-events:none;left:-50px;top:-50px;'
      + 'transition:transform .12s;box-shadow:0 0 0 3px rgba(255,255,255,.7)';
    document.documentElement.appendChild(d);
  };
  document.addEventListener('mousemove', e => { mk(); const d = document.getElementById('__cur'); d.style.left = e.clientX + 'px'; d.style.top = e.clientY + 'px'; }, true);
  document.addEventListener('mousedown', () => { const d = document.getElementById('__cur'); if (d) d.style.transform = 'scale(.6)'; }, true);
  document.addEventListener('mouseup', () => { const d = document.getElementById('__cur'); if (d) d.style.transform = 'scale(1)'; }, true);
})();
"""

CARD_JS = """
([title, line]) => {
  const old = document.getElementById('__card'); if (old) old.remove();
  const d = document.createElement('div'); d.id = '__card';
  d.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:#0f172a;color:#fff;display:flex;flex-direction:column;'
    + 'align-items:center;justify-content:center;text-align:center;font-family:system-ui,Segoe UI,sans-serif;padding:80px';
  d.innerHTML = '<div style="font-size:26px;letter-spacing:.2em;color:#fbbf24;font-weight:700;margin-bottom:28px">SEVASETU V2 &middot; BACKUP DEMO</div>'
    + '<div style="font-size:64px;font-weight:800;line-height:1.1;max-width:1300px">' + title + '</div>'
    + '<div style="font-size:34px;color:#cbd5e1;margin-top:34px;max-width:1200px;line-height:1.35">' + line + '</div>';
  document.documentElement.appendChild(d);
}
"""

warnings = []
chapters = []
steps = []
T0 = [0.0]


def now():
    return time.time() - T0[0]


def fmt(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def pause(ms):
    page.wait_for_timeout(int(ms * args.slow))


def card(title, line, hold=2800, chapter=True):
    if chapter:
        chapters.append((now(), title))
    page.evaluate(CARD_JS, [title, line])
    pause(hold)
    page.evaluate("document.getElementById('__card')?.remove()")
    pause(350)


def note(msg):
    steps.append(f"[{fmt(now())}] {msg}")
    print(steps[-1], flush=True)


def glide_click(loc, hold_after=800, timeout=20000):
    loc.first.wait_for(state="visible", timeout=timeout)
    loc.first.scroll_into_view_if_needed()
    pause(350)
    box = loc.first.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=22)
    pause(350)
    loc.first.click()
    pause(hold_after)


def move_to(loc, hold=800):
    loc.first.scroll_into_view_if_needed()
    box = loc.first.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=22)
    pause(hold)


def step(name, fn):
    note(name)
    try:
        fn()
    except Exception as e:  # keep recording, report afterwards
        warnings.append(f"{name}: {str(e).splitlines()[0][:200]}")
        note(f"  WARNING {warnings[-1]}")
        try:
            page.screenshot(path=str(OUT / f"warn_{len(warnings)}.png"))
        except Exception:
            pass


def persona(label):
    glide_click(page.get_by_role("radio", name=re.compile(label)), 1200)


def nav(label):
    glide_click(page.get_by_role("link", name=label, exact=True), 1500)


def row_of(alias):
    return page.get_by_text(alias, exact=True).first.locator(
        "xpath=ancestor::*[.//button[normalize-space()='Decline']][1]")


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--disable-gpu-vsync"])
    ctx = browser.new_context(
        viewport={"width": 1600, "height": 900},
        record_video_dir=str(OUT / "raw"),
        record_video_size={"width": 1600, "height": 900},
    )
    ctx.add_init_script(CURSOR_JS)
    ctx.add_init_script("if (!localStorage.getItem('persona')) localStorage.setItem('persona','poster')")
    page = ctx.new_page()
    T0[0] = time.time()
    page.set_default_timeout(30000)
    issued = {}

    def on_resp(r):
        try:
            if r.request.method == "POST" and r.url.rstrip("/").endswith("/credentials") and r.ok:
                issued.update(r.json())
        except Exception:
            pass
    page.on("response", on_resp)

    page.goto(BASE + "/poster")
    page.evaluate("localStorage.setItem('persona','poster')")
    page.reload()
    pause(1500)
    card("A scripted walkthrough of SevaSetu v2",
         "One platform that ranks people blind, explains every decision, gates every model, and proves every credential.", 4200)

    # 1 + 2 poster blind rank and name-swap probe
    def s1():
        card("1. The poster ranks applicants blind",
             "Names, gender, college and photo are stripped before scoring. The poster sees an alias and evidence only.")
        glide_click(page.get_by_role("button", name="Rank applicants"), 2500)
        page.get_by_role("button", name="Shortlist").first.wait_for()
        move_to(page.get_by_text("Blind review.", exact=False), 3500)
        move_to(page.get_by_text("Hidden text / prompt injection detected, held"), 4000)
    step("blind rank", s1)

    def s2():
        card("2. Name-swap probe",
             "Re-score every candidate under a different name. A fair ranker should not move. A naive one does.")
        glide_click(page.get_by_role("button", name="Run name-swap probe"), 2000)
        page.get_by_text("0 of 40 moved").first.wait_for()
        move_to(page.get_by_text("0 of 40 moved"), 6000)
        move_to(page.get_by_text(re.compile(r"34 of 40 moved")), 5000)
    step("name-swap probe", s2)

    # 3 shortlist top 5
    def s3():
        card("3. The poster shortlists the top 5",
             "The agent only recommends. Every decision is made by a human.")
        for i in range(5):
            glide_click(page.get_by_role("button", name="Shortlist", exact=True).nth(i), 900)
        pause(2500)
    step("shortlist top 5", s3)

    # 4 decline Aarti
    def s4():
        card("4. Declining someone needs a reason",
             "The poster declines one applicant and must pick a reason, which is logged and shown to the applicant.")
        r = row_of("C-4608D")
        r.scroll_into_view_if_needed()
        pause(1500)
        glide_click(r.get_by_role("button", name="Decline", exact=True), 1200)
        sel = page.get_by_label("Decline reason").first
        move_to(sel, 700)
        sel.select_option(label="A must-have criterion is missing")
        pause(1200)
        glide_click(page.get_by_role("button", name="Confirm decline"), 1500)
        page.get_by_text("you chose decline").first.wait_for()
        pause(3500)
    step("decline Aarti", s4)

    # 5 coach
    def s5():
        card("5. Aarti sees why, and what would help",
             "A seeker gets an honest estimate, a group view of shortlisted people, and the cheapest verified change.")
        persona("Aarti")
        nav("Applications")
        glide_click(page.get_by_role("link", name=re.compile("Why not selected")).or_(
            page.get_by_role("button", name=re.compile("Why not selected"))), 2500)
        move_to(page.get_by_text("58%").first, 4500)
        move_to(page.get_by_text("Group view of 5 shortlisted people"), 3500)
        glide_click(page.get_by_role("button", name=re.compile("Link this verified credential")), 600)
        page.get_by_text("74%").first.wait_for()
        pause(1800)
        move_to(page.get_by_text("74%").first, 5500)
    step("coach", s5)

    # 8 Gate Room
    def s8():
        card("6. The Gate Room: no model ships unchecked",
             "Two candidate models are tested on simulated users. A model that is more accurate but unfair is blocked.")
        persona("Platform admin")
        nav("Gate Room")
        pause(3000)
        move_to(page.get_by_text("Simulated").first, 3000)
        move_to(page.get_by_text("BLOCKED").first, 4500)
        glide_click(page.get_by_role("button", name=re.compile("Approve \\(human\\)")).first, 2500)
        pause(2500)
        glide_click(page.get_by_role("button", name=re.compile("Try to approve anyway")).first, 1500)
        pause(4500)
    step("gate room", s8)

    # 7 Proof ledger + QR
    def s7():
        card("7. Proof ledger and signed credentials",
             "An organiser confirms a contribution. The credential is signed, chained in a ledger, and anyone can verify it.")
        persona("Awadh Code Club")
        nav("Proof ledger")
        pause(2500)
        glide_click(page.get_by_role("button", name="Confirm and issue credential"), 2500)
        page.get_by_text(re.compile("added to the ledger as entry")).first.wait_for()
        pause(2500)
        glide_click(page.get_by_role("button", name="Enlarge QR code"), 4500)
        page.keyboard.press("Escape")
        pause(800)
        page.evaluate("document.querySelector('[aria-label=\"Close\"]')?.click()")
        pause(1200)
        move_to(page.get_by_text("Chain intact").first, 2500)
        glide_click(page.get_by_role("button", name="Tamper test"), 1500)
        page.get_by_text(re.compile("Chain broken at entry")).first.wait_for()
        pause(1500)
        move_to(page.get_by_text(re.compile("untrusted after the break")).first, 5000)
        glide_click(page.get_by_role("button", name=re.compile("Restore and re-verify")), 1500)
        page.get_by_text("Chain intact").first.wait_for()
        pause(2500)
    step("proof ledger", s7)

    def s7b():
        url = issued.get("public_verify_url")
        if not url:
            raise RuntimeError("no public_verify_url captured from POST /credentials")
        card("8. Anyone can verify the credential, offline-style",
             "The signed document is in the link itself. The public verifier page checks the signature in the browser.")
        page.goto(url, wait_until="load")
        pause(6000)
        page.get_by_text(re.compile("valid|verified|signature", re.I)).first.wait_for(timeout=20000)
        pause(7000)
        page.goto(BASE + "/proof", wait_until="load")
        pause(2500)
    step("public verifier", s7b)

    # 10 Kabir parent approval
    def s10():
        card("9. A 17-year-old needs a parent's approval",
             "The parent confirms with Aadhaar QR codes. Only the masked number is kept, never the full one.")
        persona("Kabir")
        nav("Parent approval")
        pause(2500)
        send = page.get_by_role("button", name="Send approval request")
        if send.count():
            page.get_by_role("textbox").first.click()
            page.keyboard.type("parent@example.com", delay=70)
            pause(800)
            glide_click(send, 2500)
        page.get_by_text("Waiting for parent").first.wait_for()
        pause(2500)
        if not page.get_by_role("link", name=re.compile("Open as the parent")).count():
            page.get_by_placeholder("parent@example.com").click()
            page.keyboard.type("parent@example.com", delay=70)
            pause(800)
            glide_click(page.get_by_role("button", name="Send a new link"), 2500)
        href = page.get_by_role("link", name=re.compile("Open as the parent")).first.get_attribute("href")
        page.goto(href if href.startswith("http") else BASE + href, wait_until="load")
        pause(3000)
        page.get_by_text(re.compile("asking you to approve")).first.wait_for()
        buttons = page.get_by_role("button", name="Use a test QR")
        glide_click(buttons.first, 1800)
        glide_click(page.get_by_role("button", name="Use a test QR").first, 1800)
        pause(1500)
        move_to(page.get_by_text(re.compile(r"[Xx•*]{4,}.*\d{4}|\d{4}$")).first, 3000) if page.get_by_text(re.compile(r"[Xx•*]{4,}")).count() else None
        glide_click(page.get_by_role("button", name=re.compile("Yes, I approve")), 3500)
        pause(3500)
        page.goto(BASE + "/parent-approval", wait_until="load")
        page.get_by_text(re.compile("approved", re.I)).first.wait_for(timeout=20000)
        pause(4500)
    step("kabir parent approval", s10)

    # 9 trap
    def s9():
        card("10. The trap: the agent will not invent skills",
             "A plain AI claims skills Aarti does not have. Our agent only claims what her verified facts support.")
        persona("Aarti")
        nav("The trap")
        pause(4000)
        move_to(page.get_by_text("Plain AI").first, 5000)
        move_to(page.get_by_text("Our agent").first, 5000)
        move_to(page.get_by_text(re.compile("Earn it instead")).first, 4500)
    step("trap", s9)

    # Team Agent
    def s11():
        card("11. Team Agent",
             "Forms balanced teams: every role covered, shared language, and teenagers only with teenagers.")
        persona("Awadh Code Club")
        nav("Team Agent")
        pause(3500)
        glide_click(page.get_by_role("button", name="Form teams"), 4000)
        pause(5000)
    step("team agent", s11)

    # Scam Shield
    def s12():
        card("12. Scam Shield",
             "Unsafe postings are kept out of the feed, with the plain reasons why.")
        persona("Aarti")
        nav("Opportunities")
        pause(3000)
        glide_click(page.get_by_text(re.compile(r"Hidden by Scam Shield")), 3500)
        pause(5000)
    step("scam shield", s12)

    # Eval dashboard
    def s13():
        card("13. The evaluation dashboard",
             "Every number the platform claims comes from a stored, re-runnable evaluation.")
        persona("Platform admin")
        nav("Eval dashboard")
        pause(4500)
        page.mouse.wheel(0, 500)
        pause(3500)
        page.mouse.wheel(0, 500)
        pause(3500)
        page.mouse.wheel(0, 600)
        pause(3500)
    step("eval dashboard", s13)

    card("SevaSetu v2", "Blind ranking. Honest explanations. Gated models. Verifiable proof.", 4500, chapter=False)
    total = now()
    video = page.video
    ctx.close()
    vpath = Path(video.path())
    browser.close()

target = OUT / "backup-demo.webm"
if target.exists():
    target.unlink()
vpath.replace(target)
with open(OUT / "chapters.txt", "w", encoding="utf-8") as f:
    f.write("0:00 Intro\n" if not chapters or chapters[0][0] > 1 else "")
    for t, name in chapters:
        f.write(f"{fmt(t)} {name}\n")
    f.write(f"{fmt(total)} End\n")
(OUT / "steps.log").write_text("\n".join(steps + [""] + ["WARN " + w for w in warnings]), encoding="utf-8")
print(f"\nrecorded {target} ({fmt(total)}), {len(warnings)} warnings")
for w in warnings:
    print("  WARN", w)
