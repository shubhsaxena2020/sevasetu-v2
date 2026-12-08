# Frontend brief: Ladder (working title, repo "SevaSetu v2")

This brief is for the agent building the frontend. It explains what the product is, who uses it, every screen, the
API each screen calls, the demo story the screens must support, the visual system, and the copy rules. The backend is
finished and tested. **Do not change the backend.** If a screen needs data the API does not return, say so; do not invent it.

- Event: AI Kaushal 2026 final (InMobi), use case UC16, IIIT Lucknow. Judges see a live 3-minute demo.
- Repo: `C:\Users\shubh\Projects\sevasetu-v2` (GitHub `shubhsaxena2020/sevasetu-v2`, private).
- Backend: FastAPI on `http://127.0.0.1:8010`. Interactive API docs: `http://127.0.0.1:8010/docs`.
- Frontend stack (keep it): Vite + React 19 + TypeScript + Tailwind CSS v4 + lucide-react icons + `qrcode.react`.
  Dev server on port 5173. The dev server proxies `/api/*` to the backend (see `frontend/vite.config.ts`).
- A working reference frontend already exists in `frontend/`. You may restyle or rebuild screens, but **reuse the typed
  API client** in `frontend/src/lib/api.ts` and `frontend/src/lib/apiExtra.ts`: those types were written from live
  responses and are the source of truth for every request and response shape.
- Language: English only. No Hinglish. No government or "seva portal" framing.

---

## 1. The product in one minute

**One line:** an agent-first opportunity marketplace for young people aged 15 and over. It covers volunteering,
hackathons, competitions, learning, freelance work, internships and jobs, and it is built on **verified** experience
instead of self-claimed experience.

**The idea judges should leave with:** volunteering, hackathons and competitions are where a young person with an
empty resume **earns proof**. Internships, freelance work and jobs are where that proof gets **spent**. An agent spends
it for them, and the agent cannot lie: every line it writes is backed by a verified fact.

**Headline:** "Your first verified hour becomes the proof that gets you your first job, and an agent that cannot lie
spends that proof for you."

**Closing line on screen and slides:** "Earn proof. Spend proof. With agents that can't lie."

**Product name:** undecided. It lives in one place, `frontend/src/lib/brand.ts` (`BRAND = "Ladder (working title)"`,
`TAGLINE = "Verified experience, spent by an agent that cannot lie."`). Never hard-code the name anywhere else.

### UC16 mapping (show this logic in the UI, it is what the judges score)

| UC16 asks for | Where it lives |
|---|---|
| Match youth to opportunities | Career Agent: explained matches, Opportunities feed |
| Form teams | Team Agent |
| Track and verify contributions | Organiser confirms a contribution, signed credential, hash-chained ledger |
| Keep a record | The verified Passport, which the agents then use |

---

## 2. Who uses it (four roles, five demo personas)

Sign-in is a demo token: there are no passwords. A persona switcher in the sidebar picks who you are. Each persona
calls `POST /auth/demo-token` and sends the returned token as `Authorization: Bearer <token>` on every request.
The existing logic is in `frontend/src/lib/session.tsx`; keep its behaviour:
- on a 401, sign the persona in again once and retry (the API may have restarted);
- retry the first sign-in for about 15 seconds while the API starts;
- after a persona switch, if the current page is not allowed for the new role, go to that role's home page.

| Persona | Role | Who they are | Home page |
|---|---|---|---|
| **Aarti** (`sub: p-aarti`) | `person` | Seeker, age 16 | `/feed` |
| **Kabir** (`sub: p-50505b5150e040d5be74c9904c2b5417`) | `person` | Seeker, age 17, needs parent approval | `/feed` |
| **Gomti Reading Circle** (`sub: poster-gomti`) | `poster` | Posted a freelance gig; ranks applicants | `/poster` |
| **Awadh Code Club** (`sub: organiser-awadh`) | `organiser` | Runs a coding-for-kids drive; confirms contributions, forms teams | `/poster` |
| **Platform admin** (`sub: admin-platform`) | `admin` | Approves models, watches evals | `/gate` |

Poster and organiser personas act for an organisation. Their `org_id` is looked up from a seeded posting
(`demo-gig` for Gomti, `demo-drive` for Awadh) via `GET /opportunities/{id}` and passed to `POST /auth/demo-token`.

Age rules that the UI must reflect:
- 15 to 17 is the **teen** tier. A teen cannot apply until a parent approves (see Parent approval). Hazardous work is 18+.
- The feed shows an `eligibility` object per posting; show why something is not open to them, never hide the reason.

---

## 3. The five agents and the trust layer

The product is these agents, not a list of tabs. Each screen should make clear which agent is acting.

| Agent | Side | What it does |
|---|---|---|
| **Career Agent** | seeker | Finds opportunities on every rung the person is allowed, picks the best few under the person's rules (the **mandate**: types, minimum fit, daily/weekly/per-organisation caps, pay floor, locations), and applies with a resume and note where every line is backed by a verified fact. Shows its full reasoning in an **X-ray**. |
| **Ranking Agent** | poster | Ranks applicants **blind** (no name, gender, photo, college, graduation year or city) against the poster's rubric, cites evidence for every score, gives a qualifying % **with a range**, and recommends shortlist or hold. It never rejects anyone: only a human can decline, and a reason is required. |
| **Rejection Coach** | seeker | After a decision, shows "Why not selected?": the gaps against the rubric, a group view of shortlisted people (group shares only, never one person), and the cheapest changes that would help, each **proved** by re-running the same ranker in a sandbox (58% to 74% in the demo). |
| **Team Agent** | organiser | Forms balanced teams for volunteer drives, hackathons and freelance squads (constraint solver), explains each team, and lists who could not be placed and why. |
| **Learning loop** | platform | Learns from outcomes, but every new model must pass an offline evaluation, a fairness gate and a human approval in the **Gate Room**. A more accurate model that fails fairness is blocked. |

Trust layer (cross-cutting, show it, it wins the responsible-AI criterion):
- **Truth gate:** the tailored resume and cover note keep only lines backed by the person's facts; unsupported lines are dropped and shown as dropped. "The trap" page puts a plain AI next to ours.
- **Guard:** hidden text and prompt injection in uploaded documents are detected; that application is held and flagged.
- **Scam Shield:** unsafe postings are hidden from the feed, with plain reasons, in a collapsed "Hidden by Scam Shield" box.
- **Name-swap probe:** swap names, gender and college across the pool and re-rank. Our blind ranker: 0 of 40 moved. A naive ranker that reads names: 34 of 40 moved, biggest jump 10 places.
- **Proof layer:** an organiser confirms a contribution, a signed credential is issued (Ed25519, Open Badges 3.0-shaped, "self-validated", never "certified"), and an entry is added to a hash-chained ledger. A **tamper test** shows exactly which entry breaks.
- **Public verifier:** `https://volunteer-verify.vercel.app` checks a credential entirely in the browser. The credential travels in the URL fragment (`#c=...`), so nothing is sent to any server. The backend returns this link as `public_verify_url` when a credential is issued.
- **Teen consent:** a parent approves through a one-time link with an Aadhaar Secure QR check for parent and child. Only the masked number (`XXXX-XXXX-1234`) is ever stored or shown. Use **test QR** data in the demo and label it as test data.
- **Data protection:** identity (name, email, phone, college) is kept apart from what rankers see, encrypted with a per-person key: `GET/PUT /me/identity`. `POST /me/erase` with `{"confirm": "ERASE"}` destroys that key (crypto-shredding); after it `GET /me/identity` returns `{"erased": true}`. Events about under-18s never enter model training.

---

## 4. Screens

Navigation is a left sidebar with three groups (Seeker, Poster, Platform) and a persona switcher at the bottom.
Each route has a `roles` list; show only allowed routes. The route registry is `frontend/src/routes.tsx`.

Every screen needs four states: **loading** (a spinner with a short label), **empty** (a sentence that says what to do),
**error** (plain message plus a Retry button; use the API's machine code from `ApiError.code` where present), and **ready**.

### Seeker (role `person`)

| Route | Title | Purpose | API | Key UI |
|---|---|---|---|---|
| `/feed` | Opportunities | Everything the person may apply to, all 7 types; duplicates collapsed into one card | `GET /opportunities?q=&type=&remote=&limit=24&offset=` (`SearchResult`), `hidden_only=true` for the Scam Shield box | Search box, type chips (volunteering, hackathon, competition, learning, freelance, internship, job), "Remote only", count "N opportunities after removing duplicates", card grid, "Show more", collapsed red "Hidden by Scam Shield (N)" box with reasons |
| (card / detail) | Opportunity | One posting | `GET /opportunities/{id}` | Org name + verified badge, type, location, pay (`comp`), skills, deadline (`valid_through`), eligibility reason, trust reasons, "Also listed at" copies; actions: Apply (native postings) or "Apply on their site" (external), "Tailor my application" |
| `/agent` | My agent | Run the Career Agent and see what it did | `POST /agent/run` (`Digest`), `GET /agent/runs/{run_id}` (`AgentRun`) | "Run my agent" button; summary "3 applied, 7 need your approval, 14 skipped"; lists Applied / Needs your approval (approve or skip each) / Skipped with reasons / Ready to submit yourself (external); **Agent X-ray**: steps (plan, tool, policy, llm, output) with tokens, latency, cost in ₹, expandable details; trim long arrays to 3 items + "and N more" |
| `/mandate` | Mandate | The rules the agent must obey | `GET /me` (`Me.mandate`), `PUT /me/mandate` | Types, minimum fit slider, caps (daily, weekly, per organisation), pay floor, locations, excluded orgs, approval threshold, expiry |
| `/applications` | Applications | Every application and its state | `GET /applications` (`ApplicationRow[]`), `POST /applications/{id}/move` (withdraw, approve) | State badge per row (draft, queued, needs approval, submitted, viewed, held, shortlisted, advanced, offered, accepted, declined, withdrawn, closed, skipped); "Why not selected?" only when `coach_available` |
| `/applications/:id/coach` | Why not selected? | The Rejection Coach | `GET /applications/{id}/coach` (`CoachReport`), `POST /applications/{id}/coach/simulate` (`Simulation`) | "Where you stand": % with range; "What shortlisted applicants had": "Group view of N shortlisted people" (or "Example profile built from the rubric" when too few); "Cheapest changes that would help": cards with source badge (Verified credential / Document / Self-claim) and "Link this verified credential"; on simulate, count the number up (58% to 74%, "Likely range 71% to 77%") and say "an estimate; nothing was changed on your real application"; optional "Try adding keywords instead" showing keywords barely move it |
| `/passport` | Passport | The verified record | `GET /me` (facts, credentials), `GET /credentials/{id}`, `GET /verify/credential/{id}` | Facts grouped by source strength; credential cards with QR; QR should encode `public_verify_url` (from `GET /credentials/{id}/public-url`) |
| `/skill-gaps` | Skill gaps | Which skills unlock the most opportunities | `GET /me/skill-gaps` | Reachable now, one or two skills away, per skill: unlocks, median pay change, "Learn it" links |
| `/tailor`, `/tailor/:oppId`, `/applications/:id/tailor` | Tailor | Truth-gated resume and cover note for one posting | `POST /tailor`, `POST /applications/{id}/tailor` (`TailorResult`) | Every bullet shows the fact it came from; "Dropped by the truth gate" list with the reason; gaps with "Earn it instead" options; budget line (calls, tokens, ms, ₹) |
| `/trap` | The trap | Plain AI vs our agent on a posting she does not fit | `GET /demo/trap?person_id=&opportunity_id=` (`TrapResult`) | Two columns. Left "Plain AI": invented skills marked red, badge with unsupported-line count. Right "Our agent": only supported claims, "Not claimed", "Earn it instead". "Run it again" button |
| `/resume-lab` | Try your resume | Upload a PDF, see extracted facts with their location on the page and matches | `POST /resume/parse` (multipart, `ParseResult`) | PDF page with highlight boxes per fact, facts list, matches with matched/missing skills, guard warning if hidden text found |
| `/parent-approval` | Parent approval | Teen asks a parent to approve | `POST /consents` `{parent_email}`, then poll `GET /me` every 3 s | States: "Ask a parent to approve" (email field), "Waiting for parent" (link box + "Open as the parent" + "Send a new link"), approved |
| `/consent/:token` (public, no sidebar) | Parent consent | What the parent sees | `GET /consents/link/{token}`, `POST /consents/link/{token}/decide`, `POST /demo/aadhaar-qr` (test QR), `POST /consents/link/{token}/withdraw` | "Your child (17) is asking you to approve their account", plain consent text and version, two QR inputs each with "Use a test QR", "Yes, I approve" / "No"; after approval show masked numbers only and the ledger entry number |

### Poster and organiser (roles `poster`, `organiser`)

| Route | Title | Purpose | API | Key UI |
|---|---|---|---|---|
| `/poster` | Poster console | Blind ranking and decisions | `GET /postings/mine`, `PUT /postings/{id}/rubric`, `POST /postings/{id}/rank`, `GET /postings/{id}/ranking` (`RankingOut`), `POST /postings/{id}/probe/name-swap`, `POST /postings/{id}/candidates/{alias}/decision` (`DecisionOut`) | Posting cards (applicants count, rubric badge); rubric editor (criteria must/nice with weights; disallowed attributes like college, age, gender are refused); blue "Blind review" banner; red banner when an application had hidden text (row shows "Hidden text / prompt injection detected, held"); ranked rows: alias (e.g. C-4608D), rank, qualifying % with range, evidence per criterion with quotes, gaps, recommendation; actions Shortlist / Hold / Advance / Decline; Decline needs a reason code ("A must-have criterion is missing" etc.) and confirmation; after a decision show "Agent recommended X, you chose Y"; name-swap probe card with two tiles |
| `/teams` | Team Agent | Form and repair teams (organiser) | `POST /teams/form`, `POST /teams/repair` (`TeamsResult`) | Team cards with roles, language, skills; "Unplaced" list with a reason per person; repair when someone leaves |

### Platform (organiser and admin)

| Route | Title | Roles | API | Key UI |
|---|---|---|---|---|
| `/proof` | Proof ledger | organiser, admin | `POST /credentials` (`IssuedCredential`, includes `public_verify_url`), `GET /ledger/verify?tamper_seq=` (`LedgerView`) | "Confirm a contribution" form (volunteer, what they did, hours, skills) and "Confirm and issue credential"; result card "Signed and added to the ledger as entry #N" + QR (click to enlarge, "Scan to verify"); "Development issuer key, self-validated, not third-party certified" note; "Ledger chain" newest first, banner "Chain intact" or red "Chain broken at entry #N"; "Tamper test" and "Restore and re-verify"; scroll the broken entry into view; entries after the break marked "untrusted after the break" |
| `/gate` | Gate Room | admin | `GET /gate/preregistered`, `GET /gate/runs/latest`, `POST /gate/run` (37 to 60 s), `POST /gate/models/{id}/approve` | Permanent yellow "Simulated" banner (synthetic users); preregistered thresholds; per candidate: NDCG gain, exposure parity, offline estimate vs simulator truth, gate checks pass/fail; Candidate A "Approve (human)"; Candidate B "BLOCKED" (parity 0.40) with "Try to approve anyway" that shows the 409 refusal |
| `/eval` | Eval dashboard | admin | `GET /eval/latest`, `POST /eval/run` (`EvalResults`) | Summary table; each metric labelled **measured**, **synthetic** or **simulated** with its method and n; truth-gate catch rate, matching vs keyword, spray vs mandate, guard, name-swap, cost per tailored application in ₹, time to verify |
| `/coverage` | Coverage gaps | organiser, admin | `GET /analytics/coverage` | Areas with seekers vs opportunities, "gap" flags, small areas suppressed for privacy (say how many) |

Public pages (no login, no sidebar), both already routed in `frontend/src/App.tsx`:
- `/consent/:token`: the parent consent page (see the Seeker table).
- `/verify/credential/:id`: the in-app verify page, which asks our API (`GET /verify/credential/{id}`).

The judge-facing verifier is the separate static site `verify-web/`, deployed at `https://volunteer-verify.vercel.app`.
It works without our API. Do not rebuild it inside the app; QR codes should point at it via `public_verify_url`.

---

## 5. The demo story the UI must support (3 minutes, in this order)

Full click path with exact labels: `docs/DEMO-RUNBOOK.md`. Keep every button label listed there, or update the runbook.

1. **Gomti Reading Circle, Poster console:** ranked list of 40 applicants, blind banner, red hidden-text banner.
2. **Name-swap probe:** blind 0 of 40 moved vs naive 34 of 40, biggest jump 10.
3. **Shortlist the top 5**, then **decline Aarti** (alias C-4608D) with a reason.
4. **Aarti, Applications, Why not selected?:** 58%, group view of 5 shortlisted, link a verified credential, 58% counts up to 74% (71 to 77).
5. **Aarti, My agent:** 3 applied, 7 need approval, 14 skipped; Agent X-ray.
6. **Awadh Code Club, Proof ledger:** issue a credential, QR, tamper test, restore.
7. **Platform admin, Gate Room:** A approved, B blocked on parity, approve-anyway refused.
8. **Aarti, The trap:** plain AI invents skills; ours does not.
9. **Kabir, Parent approval:** parent tab, test QRs, approve, the teen tab flips to approved within 3 s.

Design for the stage: readable from 5 metres (base text 16 px+, key numbers 32 px+), full-screen at 1600x900,
no hover-only information, and the important result visible without scrolling where possible.

---

## 6. API basics

- Base URL in the browser: `/api` (proxied to `http://127.0.0.1:8010`). Override with `VITE_API_URL` if needed.
- Auth: `POST /auth/demo-token` with `{ "sub": "...", "role": "person|poster|organiser|admin", "org_id": null }` returns `{ "token": "...", "role": "..." }`. Send `Authorization: Bearer <token>`.
- Errors: FastAPI shape `{ "detail": ... }`. `detail` is either a string or `{ "error": "<machine_code>", "message": "..." }`. Common codes: `illegal_transition` (409), `coach_after_outcome` (409), `external_posting` (409, includes `apply_url`), `posting_hidden` (409, includes `reasons`), eligibility codes (403). Show `message` to the user, branch on `error`.
- Status codes to expect: 401 (sign in again), 403 (not allowed: show why), 404, 409 (state conflict: show the message), 422 (validation).
- Health: `GET /health`.
- Full typed list of every call: `frontend/src/lib/api.ts` (object `api`) and `frontend/src/lib/apiExtra.ts`. Use them as they are.

---

## 7. Visual system

Calm, trustworthy, readable. Think public-interest product, not a startup landing page. Current tokens
(`frontend/src/index.css`, Tailwind v4 `@theme`):

| Token | Value | Use |
|---|---|---|
| `--font-sans` | Manrope Variable | everything |
| `paper` | `#f6f5f1` | page background |
| `surface` | `#ffffff` | cards |
| `ink` | `#13201d` | main text |
| `muted` / `faint` | `#5a6b66` / `#8a9894` | secondary text |
| `line` / `line-strong` | `#e3e1d9` / `#cfccc1` | borders |
| `accent` / `accent-dark` / `accent-soft` | `#0b6b5f` / `#084f46` / `#e2f0ec` | primary actions, "verified", "chain intact" |
| `warn` / `warn-soft` | `#a15c07` / `#fcf1de` | "simulated", "needs approval", untrusted-after-break |
| `danger` / `danger-soft` | `#b42318` / `#fceceb` | scam, tampered, invented skills |
| `info` / `info-soft` | `#1f4e8c` / `#e6eef8` | blind-review banner, notes |

Component rules:
- Badges for source strength everywhere a fact appears: Verified credential (accent), Document (info), Self-claim (muted).
- Every score is shown with its range (e.g. "58%, likely 55% to 61%"). Never a bare number for a prediction.
- Labels **measured / synthetic / simulated** on every metric that has one.
- Reviewer screens show aliases (C-XXXXX), never names or ids.
- Icons from lucide-react only. No emoji in the UI.
- Accessibility: WCAG AA contrast, visible focus rings, buttons are `<button>`, every input has a label, `aria-pressed` on toggles, motion kept short and respectful of `prefers-reduced-motion`.

---

## 8. Copy rules (never break these)

- Plain English, sentence case, short sentences. Explain AI output in one line a 16-year-old understands.
- **Never claim:** real-world lift from simulated data; that a qualifying % is a guarantee or calibrated on real hiring outcomes; "certified" credentials (say "signed" and "self-validated"); a real DigiLocker integration; vendor marketing numbers as fact; that DPDP gives an automated-decision right.
- The agent never rejects: write "the agent recommended", "you chose". Only a person declines, with a reason.
- Simulated things carry a visible "Simulated" label (Gate Room, simulated pools).
- Aadhaar: only the masked number, and "test data" on demo QRs.
- Say what is estimated: "an estimate; nothing was changed on your real application".

---

## 9. Run it locally

```
# backend (from the repo root)
source scripts/dev-env.sh
scripts/demo-reset.sh sevasetu_demo            # fresh demo data (about 1.5 min)
export DATABASE_URL="${DATABASE_URL%/*}/sevasetu_demo"
cd backend && uv run uvicorn sevasetu.api.app:app --port 8010

# frontend
cd frontend && npm install && npm run dev -- --port 5173 --strictPort
```

Frontend environment file: `frontend/.env` (git-ignored). It holds no secrets:
- `VITE_API_TARGET` where the dev server proxies `/api` (default `http://127.0.0.1:8010`);
- `VITE_PUBLIC_URL` optional public base for in-app links.

Checks before calling a screen done: `npm run build` passes with no TypeScript errors; the screen works for every
allowed persona; loading, empty, error and ready states all render; the runbook step for that screen still works
click by click.

---

## 10. Out of scope for the frontend

- No new backend endpoints, no database changes, no secrets in the frontend.
- No real email or SMS sending (the parent link is opened with "Open as the parent").
- No login with passwords; the persona switcher is the sign-in for the demo.
