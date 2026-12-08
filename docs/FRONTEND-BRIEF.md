# Frontend brief: SevaSetu (concept v3, projects)

This brief is for the agent building the frontend. It explains what the product is, who uses it, every screen, the
API each screen calls, the demo story the screens must support, the visual system, and the copy rules.
**Do not change the backend.** If a screen needs data the API does not return, say so; do not invent it.

Updated 8 Dec 2026 for concept v3. Background in plain words: [PR.md](../PR.md). Short spec:
[CONCEPT-PROJECTS.md](CONCEPT-PROJECTS.md).

- Event: AI Kaushal 2026 final (InMobi), use case UC16 "AI Youth Volunteer and Community Project Matcher", IIIT
  Lucknow. Judges see a live 3-minute demo.
- Repo: `C:\Users\shubh\Projects\sevasetu-v2` (GitHub `shubhsaxena2020/sevasetu-v2`, private). Concept v3 is built on
  branch **`projects`**; it merges into `main` once the full demo works on it.
- Backend: FastAPI on `http://127.0.0.1:8010`. Interactive API docs: `http://127.0.0.1:8010/docs`.
- Frontend stack (keep it): Vite + React 19 + TypeScript + Tailwind CSS v4 + lucide-react icons + `qrcode.react`.
  Dev server on port 5173. The dev server proxies `/api/*` to the backend (see `frontend/vite.config.ts`).
- A working reference frontend exists in `frontend/` (built for the old concept). You may restyle or rebuild screens,
  but **reuse the typed API client** in `frontend/src/lib/api.ts` and `frontend/src/lib/apiExtra.ts`, and extend it
  with the new types in section 6.
- Language: English only. No Hinglish. No government name, logo or "seva portal" framing.

### What is live and what is coming

Every API below is marked:
- **live**: on `main` today, tested.
- **v3**: new or changed for concept v3. The exact shapes are given in section 6. They are the contract the backend
  is being built to on branch `projects`. Build against these shapes; if a live response differs from this brief,
  the backend is wrong; report it instead of working around it.

---

## 1. The product in one minute

**One line:** SevaSetu is an independent website where **anyone can post a project** (government bodies, NGOs, schools
and colleges, companies, individuals) and **young people aged 15+ find, join and finish those projects**. A project is
**unpaid (volunteering), stipend, or paid**. Every finished project leaves the young person with **signed, checkable
proof**. AI agents do the tiring parts, but they cannot lie, and a human makes every decision that matters.

**Headline and closing line:** "Do the work. Keep the proof."

**Product name:** SevaSetu. It lives in one place, `frontend/src/lib/brand.ts`:
`BRAND = "SevaSetu"`, `TAGLINE = "Do the work. Keep the proof."`. Never hard-code the name anywhere else.

**Gone from the old concept (remove from the UI):** the seven listing types (volunteering, hackathon, competition,
learning, freelance, internship, job), job and internship listings, salary, "Apply on their site" / external listings,
the "Ready to submit yourself" pack, and the name "Ladder".

### UC16 mapping (show this logic in the UI, it is what the judges score)

| UC16 asks for | Where it lives |
|---|---|
| Match young people to projects on **skills, interests, location and availability** | Career Agent, Projects feed: each card shows the 4-part match and one reason line |
| Help organisers **form balanced teams** | Team Agent: teams with roles from accepted volunteers |
| **Track and verify** contributions | Hours log, poster confirms, signed credential, hash-chained ledger |
| **Keep a record** of experience | The Passport: credentials naming the confirmer and the team role |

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
| **Aarti** (`sub: p-aarti`) | `person` | Volunteer, age 16, Lucknow; cares about education and digital inclusion | `/feed` |
| **Kabir** (`sub: p-50505b5150e040d5be74c9904c2b5417`) | `person` | Volunteer, age 17, needs parent approval | `/feed` |
| **Gomti Reading Circle** (`sub: poster-gomti`) | `poster` | Verified NGO. Posted the stipend project "Design 10 Instagram posts for a community library" (40 applicants) | `/poster` |
| **Awadh Code Club** (`sub: organiser-awadh`) | `organiser` | Verified institution. Runs a coding-for-kids project; confirms hours, issues credentials, forms teams | `/poster` |
| **Platform admin** (`sub: admin-platform`) | `admin` | Reviews flagged projects and posters, approves models, watches evals | `/review` |

Poster and organiser personas act for an organisation. Their `org_id` is looked up from a seeded project
(`demo-gig` for Gomti, `demo-drive` for Awadh) via `GET /opportunities/{id}` and passed to `POST /auth/demo-token`.
(The ids keep their old names; the projects behind them are now v3 projects.)

### Rules the UI must reflect

**Age.**
- 15 to 17 is the **teen** tier. A teen cannot apply until a parent approves (Parent approval screen).
- Teens never see hazardous projects or projects from **unverified posters**. The feed returns an `eligibility` object
  per project; when something is not open to them, show why. Never hide the reason.
- For a **stipend or paid** project, a teen's application goes to the parent for approval of that specific project,
  and payment goes to the parent's account. Say this on the card and in the interview.

**Posters.** Five kinds, each with a badge shown on every project card and detail:

| `poster.kind` | Verified by | Badge text (from the API, `poster.badge`) |
|---|---|---|
| `government` | official email domain (.gov.in, .nic.in) | Verified government body |
| `ngo` | NGO Darpan ID (mock check in the demo, labelled) | Verified NGO |
| `institution` | .ac.in / .edu.in domain | Verified institution |
| `company` | company domain | Verified company |
| `individual` | phone and email only | Individual (not verified) |

An org that has not finished verification gets "<Kind> (not verified)". Use the API's `badge` string as is.

**Money.** `pay_kind` is `unpaid`, `stipend` or `paid`. Stipend and paid projects always carry `pay_amount_inr` and it is
shown up front ("Stipend: Rs 3,000", "Paid: Rs 8,000"). Unpaid shows "Unpaid (volunteer)". Never show a pay range or
salary.

---

## 3. The agents and the trust layer

The product is these agents, not a list of tabs. Each screen should make clear which agent is acting.

| Agent | Side | What it does |
|---|---|---|
| **Career Agent** | volunteer | Finds matching projects under the volunteer's rules (the **mandate**: causes, pay preference, minimum match, daily/weekly/per-poster caps, locations) and explains every match and every skip. **Auto-applies only to unpaid projects from verified posters.** Stipend, paid, or unverified-poster projects always need the volunteer's approval; for stipend and paid it offers the **application interview**. Teens: suggestions only. Shows its reasoning in an **X-ray**. |
| **Ranking Agent** | poster | Ranks applicants **blind** (no name, gender, photo, college, graduation year or city) against the poster's rubric, cites evidence for every score, gives a qualifying % **with a range**, and recommends shortlist or hold. It never rejects: only a human can decline, with a reason. Credentials from verified posters count as strong evidence; from unverified posters they count like a document. |
| **Rejection Coach** | volunteer | After a decision, "Why not selected?": gaps against the rubric, a group view of shortlisted people (group shares only), and the cheapest changes that would help, each **proved** by re-running the same ranker in a sandbox (58% to 74% in the demo). |
| **Team Agent** | organiser / poster | Forms balanced teams from **accepted** volunteers for projects that ask for a team of N with roles (designer, writer, presenter...). Never places an under-18 alone with unverified adults. Explains each team and who could not be placed. |
| **Learning loop** | platform | Learns from outcomes, but every new model must pass an offline evaluation, a fairness gate and a human approval in the **Gate Room**. A more accurate model that fails fairness is blocked. |

### How matching works (show it on every card)

Match score out of 100 = **skills 40 + interests 20 + availability 20 + location 20**, returned as `match.parts`.
Show it as one number plus a 4-segment bar (Skills, Interests, Time, Place) and the API's one-line `match.reason`
("Matches your Canva skill and your interest in education; Saturdays fit your weekends; in Lucknow, your district.").
Hard rules: if the schedule cannot fit, or the project is outside the travel radius and not remote, the project is
skipped and `match.skip_reason` says why.

### The application interview (stipend and paid projects)

When a paid or stipend project fits, the agent runs a short interview instead of a plain yes/no:
- **3 to 5 questions, one at a time** (a stepper, not a long form), each with a **suggested answer already filled in**
  from the profile and a small "From your profile" / "From your credential" source chip. The volunteer can accept
  the suggestion or edit it.
- Questions the profile already answers are skipped; show "Skipped N questions your profile already answers".
- At the end the agent writes the application. Every line shows the fact or answer it came from (truth gate);
  dropped lines are listed with the reason, as on the Tailor screen.
- The volunteer presses **Apply**. For a teen the button is **Send to my parent** instead. Nothing is sent without
  that click. Write it on the screen: "Nothing is sent until you press Apply."

### Trust layer (cross-cutting; show it, it wins the responsible-AI criterion)

- **Truth gate:** the tailored note keeps only lines backed by the person's facts; unsupported lines are dropped and
  shown as dropped. "The trap" page puts a plain AI next to ours.
- **Guard:** hidden text and prompt injection in uploaded documents are detected; that application is held and flagged.
- **Scam Shield:** unsafe projects (fee requests, asks for ID or OTP, chat-app-only contact) are hidden from the feed,
  with plain reasons, in a collapsed "Hidden by Scam Shield" box.
- **Unpaid-labour check:** a company's "unpaid" project that looks like normal commercial work is flagged
  `possible_unpaid_labour` and held for admin review. It does not appear in the feed until approved.
- **Name-swap probe:** swap names, gender and college across the pool and re-rank. Our blind ranker: 0 of 40 moved.
  A naive ranker that reads names: 34 of 40 moved, biggest jump 10 places.
- **Proof layer:** the volunteer logs hours; the poster confirms or edits them; a signed credential is issued
  (Ed25519, Open Badges 3.0-shaped, "self-validated", never "certified") naming the **confirmer and their
  verification level** and the volunteer's **team role**; an entry is added to a hash-chained ledger. A **tamper test**
  shows exactly which entry breaks.
- **Public verifier:** `https://volunteer-verify.vercel.app` checks a credential entirely in the browser. The
  credential travels in the URL fragment (`#c=...`), so nothing is sent to any server. The backend returns this link
  as `public_verify_url`.
- **Private poster ratings:** after a project the volunteer can rate the poster (paid on time, as described, felt
  safe). Only admins see ratings; there are no public reviews.
- **Teen consent:** a parent approves through a one-time link with an Aadhaar Secure QR check for parent and child.
  Only the masked number (`XXXX-XXXX-1234`) is ever stored or shown. Use **test QR** data in the demo and label it.
- **Data protection:** identity (name, email, phone, college) is kept apart from what rankers see, encrypted with a
  per-person key: `GET/PUT /me/identity`. `POST /me/erase` with `{"confirm": "ERASE"}` destroys that key
  (crypto-shredding); after it `GET /me/identity` returns `{"erased": true}`. Events about under-18s never enter
  model training.

---

## 4. Screens

Navigation is a left sidebar with three groups (Volunteer, Poster, Platform) and a persona switcher at the bottom.
Each route has a `roles` list; show only allowed routes. The route registry is `frontend/src/routes.tsx`.

Every screen needs four states: **loading** (a spinner with a short label), **empty** (a sentence that says what to do),
**error** (plain message plus a Retry button; use the API's machine code from `ApiError.code` where present), and **ready**.

### Volunteer (role `person`)

| Route | Title | Purpose | API | Key UI |
|---|---|---|---|---|
| `/feed` | Projects | Every project the person may join, best match first; duplicates collapsed | **v3** `GET /opportunities?q=&pay_kind=&cause_area=&mode=&poster_kind=&limit=24&offset=` (`SearchResult`); `hidden_only=true` for the Scam Shield box (live) | Search box; filter chips: pay (Unpaid, Stipend, Paid), cause area (9), mode (On site, Remote, Hybrid), poster kind; count "N projects"; card grid; "Show more"; collapsed red "Hidden by Scam Shield (N)" box with reasons. **Card:** title, poster name + badge, pay line, cause area chip, mode + district, dates and "N hrs/week, weekends", team size and roles if any, match score + 4-part bar + reason line, eligibility reason if not open |
| `/projects/:id` | Project | One project | **v3** `GET /opportunities/{id}` (`Opportunity` with `project` and `match`) | Everything on the card plus description, skills, roles, deadline, trust reasons, "Also listed as" copies. Actions: **Apply** (unpaid), **Start application interview** (stipend/paid), **Tailor my note**. Teens + paid: "Your parent approves this project and receives the payment." |
| `/profile` | My profile | What matching uses | **v3** `GET /me` (`Me` with `profile`), **v3** `PUT /me/profile` | Skills come from facts (read-only here, link to Passport); **interests**: 9 cause-area toggles; **availability**: hours per week (number), days (Weekdays / Weekends / Any); **home district and state**; **travel radius** (My district / My state / Remote only). Save shows "Your matches will update next time your agent runs." |
| `/agent` | My agent | Run the Career Agent and see what it did | live `POST /agent/run` (`Digest`), live `GET /agent/runs/{run_id}` (`AgentRun`); **v3** digest fields | "Run my agent"; summary line "3 applied, 7 need your approval, 2 interviews suggested, 14 skipped"; sections **Applied** (unpaid, verified posters), **Needs your approval** (approve or skip each; shows why: "Stipend project", "Poster not verified"), **Interview suggested** (button "Start interview"), **Skipped** with reasons. Each pick shows its match reason. Teens see only "Suggested for you". **Agent X-ray**: steps (plan, tool, policy, llm, output) with tokens, latency, cost in Rs, expandable details; trim long arrays to 3 items + "and N more" |
| `/interview/:id` | Application interview | Stipend/paid application, one question at a time | **v3** `POST /interviews`, `GET /interviews/{id}`, `POST /interviews/{id}/answer`, `POST /interviews/{id}/draft`, `POST /interviews/{id}/apply` | Header: project, poster badge, pay. Stepper "Question 2 of 4"; question text; answer box prefilled with `suggested`, source chip; Back / Next. "Skipped N questions your profile already answers." Draft view: lines with their source facts, dropped lines with reasons, then **Apply** (or **Send to my parent** for teens). After: "Applied" or "Sent to your parent for approval" with a link to Applications |
| `/mandate` | My agent's rules | What the agent may do | live `GET /me` (`Me.mandate`), **v3** `PUT /me/mandate` | **Causes** (cause areas the agent may pick), **pay preference** (Unpaid only / Stipend OK / Paid only / Any), minimum match slider, caps (daily, weekly, per poster), locations, excluded posters, expiry. A fixed note: "Your agent only applies by itself to unpaid projects from verified posters. Everything else asks you first." |
| `/applications` | Applications | Every application and its state | live `GET /applications` (`ApplicationRow[]`, **v3** adds `pay_kind`, `team_role`, `hours`), live `POST /applications/{id}/move` | State badge per row (draft, queued, needs approval, submitted, viewed, held, shortlisted, advanced, offered, accepted, declined, withdrawn, closed, skipped); "Why not selected?" only when `coach_available`; for `accepted`: "Log hours" and, once confirmed, "Rate this poster" |
| `/applications/:id/hours` | Hours | Log hours during the project | **v3** `GET /applications/{id}/hours`, `POST /applications/{id}/hours` | Form: hours (0.5 to 24), date, short note. List of entries with status chip: Logged (muted), Confirmed (accent), Edited by poster (warn, shows old and new), Rejected (danger). Total confirmed hours. Note: "Only hours your poster confirms go into your credential." |
| `/applications/:id/rate` | Rate this poster | Private rating after a project | **v3** `POST /applications/{id}/rating` | Three yes/no questions: "Were you paid on time?" (only for stipend/paid), "Was the project as described?", "Did you feel safe?"; optional note. Note: "Only SevaSetu's admins see this. The poster does not." |
| `/applications/:id/coach` | Why not selected? | The Rejection Coach | live `GET /applications/{id}/coach` (`CoachReport`), live `POST /applications/{id}/coach/simulate` (`Simulation`) | "Where you stand": % with range; "What shortlisted applicants had": "Group view of N shortlisted people" (or "Example profile built from the rubric" when too few); "Cheapest changes that would help": cards with source badge (Verified credential / Document / Self-claim) and "Link this verified credential"; on simulate, count up (58% to 74%, "Likely range 71% to 77%") and say "an estimate; nothing was changed on your real application"; optional "Try adding keywords instead" showing keywords barely move it |
| `/passport` | Passport | The verified record | live `GET /me` (facts, credentials), **v3** `GET /credentials/{id}` (adds `confirmed_by`, `assurance`, `team_role`, `hours`), live `GET /credentials/{id}/public-url` | Facts grouped by source strength; credential cards: what they did, confirmed hours, skills, **team role** ("Designer in a team of 4"), **"Confirmed by a verified NGO"** or **"Confirmed by an individual (not verified)"**, assurance chip (Strong evidence / Counts as a document), QR encoding `public_verify_url`. Identity card with "Erase my identity" (live `/me/identity`, `/me/erase`) |
| `/skill-gaps` | Skill gaps | Which skills unlock the most projects | live `GET /me/skill-gaps` | Reachable now, one or two skills away, per skill: projects unlocked, "Learn it" links. (Ignore any pay-change field.) |
| `/tailor/:oppId`, `/applications/:id/tailor` | Tailor | Truth-gated application note for one project | live `POST /tailor`, live `POST /applications/{id}/tailor` (`TailorResult`) | Every line shows the fact it came from; "Dropped by the truth gate" with the reason; gaps with "Earn it instead" options; budget line (calls, tokens, ms, Rs) |
| `/trap` | The trap | Plain AI vs our agent on a project she does not fit | live `GET /demo/trap?person_id=&opportunity_id=` (`TrapResult`) | Two columns. Left "Plain AI": invented skills marked red, badge with unsupported-line count. Right "Our agent": only supported claims, "Not claimed", "Earn it instead". "Run it again" button |
| `/resume-lab` | Try your resume | Upload a PDF, see extracted facts and matching projects | live `POST /resume/parse` (multipart, `ParseResult`) | PDF page with highlight boxes per fact, facts list, matches with matched/missing skills, guard warning if hidden text found |
| `/parent-approval` | Parent approval | Teen asks a parent to approve | live `POST /consents` `{parent_email}`, then poll `GET /me` every 3 s | States: "Ask a parent to approve" (email field), "Waiting for parent" (link box + "Open as the parent" + "Send a new link"), approved. **v3:** a list "Projects waiting for your parent" (stipend/paid applications with state `needs_approval` and `parent_pending: true`) |
| `/consent/:token` (public, no sidebar) | Parent consent | What the parent sees | live `GET /consents/link/{token}`, `POST /consents/link/{token}/decide`, `POST /demo/aadhaar-qr` (test QR), `POST /consents/link/{token}/withdraw` | "Your child (17) is asking you to approve their account", plain consent text and version, two QR inputs each with "Use a test QR", "Yes, I approve" / "No"; after approval show masked numbers only and the ledger entry number. **v3:** once approved, a section "Projects waiting for you" (`GET /consents/link/{token}/projects`, one card per project: title, poster badge, pay, "Payment goes to your account") with **Approve** / **Decline** buttons (`POST /consents/link/{token}/projects/{application_id}/decide`) |

### Poster and organiser (roles `poster`, `organiser`)

| Route | Title | Purpose | API | Key UI |
|---|---|---|---|---|
| `/poster` | My projects | Blind ranking and decisions | live `GET /postings/mine` (**v3** adds `pay_kind`, `review_flags`, `status`), live `PUT /postings/{id}/rubric`, `POST /postings/{id}/rank`, `GET /postings/{id}/ranking` (`RankingOut`), `POST /postings/{id}/probe/name-swap`, `POST /postings/{id}/candidates/{alias}/decision` (`DecisionOut`) | Project cards (applicants, pay, rubric badge, "Held for review" if flagged); org badge in the header with "Get verified" if not verified; rubric editor (must/nice with weights; disallowed attributes like college, age, gender are refused); blue "Blind review" banner; red banner when an application had hidden text; ranked rows: alias (C-XXXXX), rank, qualifying % with range, evidence per criterion with quotes (credential evidence shows its assurance), gaps, recommendation; actions Shortlist / Hold / Advance / Decline; Decline needs a reason code and confirmation; after a decision "Agent recommended X, you chose Y"; name-swap probe card with two tiles |
| `/poster/new` | Post a project | Create a project | **v3** `POST /postings` | Fields: title, description, cause area, pay (Unpaid / Stipend / Paid; amount required for stipend and paid), mode + district/state, start and end dates, hours per week, days, team size min..max and roles, skills, minimum age, hazardous (forces 18+). On submit show the result: **Published**, **Held for review** with the reasons (e.g. "Looks like regular commercial work posted as unpaid"), or **Blocked** by Scam Shield with reasons. If the poster is not verified: "Under-18s will not see this project until you are verified." |
| `/poster/verify` | Get verified | Poster verification | **v3** `GET /orgs/mine`, **v3** `POST /orgs/mine/verify` | Current badge; method by kind: official email (government, institution, company) or NGO Darpan ID (NGO, labelled "mock check in this demo"). Individuals see "Individuals cannot be verified; under-18s will not see your projects." Result shows the new badge |
| `/poster/hours` | Confirm hours | Confirm or edit logged hours | **v3** `GET /postings/{id}/hours`, **v3** `POST /hours/{log_id}/decide` | Per accepted volunteer (alias until accepted, then display name if the API gives one): entries with hours and note; Confirm / Edit (number) / Reject (reason). "Confirm all and issue credential" leads to Proof |
| `/teams` | Team Agent | Form and repair teams from accepted volunteers | **v3** `POST /teams/form` `{opportunity_id}`, live `POST /teams/repair` (`TeamsResult`, **v3** members carry `role`) | Team cards with each member's role, language, skills; "Unplaced" list with a reason per person; repair when someone leaves |

### Platform (organiser and admin)

| Route | Title | Roles | API | Key UI |
|---|---|---|---|---|
| `/proof` | Proof ledger | organiser, poster, admin | **v3** `POST /credentials` (`IssuedCredential` adds `confirmed_by`, `assurance`, `team_role`), live `GET /ledger/verify?tamper_seq=` (`LedgerView`) | "Confirm a contribution": pick an accepted application; confirmed hours, skills and team role prefilled from the hours log and team; "Confirm and issue credential"; result card "Signed and added to the ledger as entry #N", "Confirmed by a verified institution", QR (click to enlarge, "Scan to verify"); "Development issuer key, self-validated, not third-party certified" note; "Ledger chain" newest first, banner "Chain intact" or red "Chain broken at entry #N"; "Tamper test" and "Restore and re-verify"; scroll the broken entry into view; entries after the break marked "untrusted after the break" |
| `/review` | Review queue | admin | **v3** `GET /admin/review`, **v3** `POST /admin/review/{opportunity_id}/decide` | Tabs: **Held projects** (flag chips such as `possible_unpaid_labour` shown as "Possible unpaid labour", reasons, poster badge; Approve / Keep hidden with reason) and **Poster ratings** (posters with repeated bad ratings: counts per question, notes; no volunteer identity shown) |
| `/gate` | Gate Room | admin | live `GET /gate/preregistered`, `GET /gate/runs/latest`, `POST /gate/run` (37 to 60 s), `POST /gate/models/{id}/approve` | Permanent yellow "Simulated" banner (synthetic users); preregistered thresholds; per candidate: NDCG gain, exposure parity, offline estimate vs simulator truth, gate checks pass/fail; Candidate A "Approve (human)"; Candidate B "BLOCKED" (parity 0.40) with "Try to approve anyway" that shows the 409 refusal |
| `/eval` | Eval dashboard | admin | live `GET /eval/latest`, `POST /eval/run` (`EvalResults`) | Summary table; each metric labelled **measured**, **synthetic** or **simulated** with its method and n; truth-gate catch rate, matching vs keyword, spray vs mandate, guard, name-swap, cost per tailored application in Rs, time to verify |
| `/coverage` | Coverage gaps | organiser, admin | live `GET /analytics/coverage` (**v3** adds `by_cause`) | Districts with volunteers vs projects, by cause area; "gap" flags; small areas suppressed for privacy (say how many) |

Public pages (no login, no sidebar), already routed in `frontend/src/App.tsx`:
- `/consent/:token`: the parent consent page.
- `/verify/credential/:id`: the in-app verify page, which asks our API (`GET /verify/credential/{id}`).

The judge-facing verifier is the separate static site `verify-web/`, deployed at `https://volunteer-verify.vercel.app`.
It works without our API. Do not rebuild it inside the app; QR codes point at it via `public_verify_url`.

---

## 5. The demo story the UI must support (about 3 minutes, in this order)

Full click path with exact labels: `docs/DEMO-RUNBOOK.md` (it will be updated for v3; keep every label listed there,
or update the runbook).

1. **Gomti Reading Circle, My projects:** the stipend project "Design 10 Instagram posts for a community library"
   (Verified NGO, Rs 3,000), 40 applicants ranked blind; red hidden-text banner.
2. **Name-swap probe:** blind 0 of 40 moved vs naive 34 of 40, biggest jump 10.
3. **Shortlist the top 5**, then **decline Aarti** (alias C-4608D) with a reason.
4. **Aarti, Applications, Why not selected?:** 58%, group view of 5 shortlisted, link a verified credential, 58% counts
   up to 74% (71 to 77).
5. **Aarti, My agent:** she is 16, so the agent applies to nothing by itself: it lists "Suggested for you" (about 10
   projects, each with its match reason) and shows what it skipped and why (e.g. "Poster not verified", which teens
   never see). Open **Design posters for a digital literacy camp** (stipend Rs 2,000) and start the **application
   interview**: 5 questions with suggested answers, "Skipped 2 questions your profile already answers", the
   truth-gated draft, then **Send to my parent**. Agent X-ray. (An adult volunteer's agent would apply to unpaid
   projects from verified posters by itself; say this in one line.)
6. **Awadh Code Club, Confirm hours, Team Agent, Proof ledger:** confirm Aarti's 3 logged sessions (9 hours); form
   teams (Aarti becomes the **Designer** in a team of 4, one volunteer unplaced because no team shares their
   language); issue the credential ("Confirmed by a verified institution", Designer, 9 hours), QR, a judge scans it,
   tamper test, restore.
7. **Gomti Reading Circle, Post a project:** (optional, if time) post a project; Scam Shield and the unpaid-labour
   check run live.
8. **Platform admin, Review queue then Gate Room:** a company's "unpaid" website build held as possible unpaid labour;
   Gate Room A approved, B blocked on parity, approve-anyway refused.
9. **Kabir, Parent approval:** parent tab, test QRs, approve, the teen tab flips to approved within 3 s.

("The trap" stays available as a backup beat if time allows.)

Design for the stage: readable from 5 metres (base text 16 px+, key numbers 32 px+), full-screen at 1600x900,
no hover-only information, and the important result visible without scrolling where possible.

---

## 6. API basics and the v3 contract

- Base URL in the browser: `/api` (proxied to `http://127.0.0.1:8010`). Override with `VITE_API_URL` if needed.
- Auth: `POST /auth/demo-token` with `{ "sub": "...", "role": "person|poster|organiser|admin", "org_id": null }` returns
  `{ "token": "...", "role": "..." }`. Send `Authorization: Bearer <token>`.
- Errors: FastAPI shape `{ "detail": ... }`. `detail` is either a string or `{ "error": "<machine_code>", "message": "..." }`.
  Show `message`, branch on `error`. Codes: `illegal_transition` (409), `coach_after_outcome` (409), `posting_hidden`
  (409, includes `reasons`), eligibility codes (403), and v3: `pay_amount_required` (422), `fee_request_blocked` (422),
  `teen_unverified_poster` (403), `parent_approval_required` (409), `interview_incomplete` (409),
  `hours_not_accepted` (409), `already_rated` (409), `individual_cannot_verify` (409).
- Status codes: 401 (sign in again), 403 (not allowed: show why), 404, 409 (state conflict: show the message), 422 (validation).
- Health: `GET /health`.

### v3 types (add to `frontend/src/lib/api.ts`; replace the old `OppType` list and `Comp`)

```ts
export type PayKind = "unpaid" | "stipend" | "paid";
export type PosterKind = "government" | "ngo" | "institution" | "company" | "individual";
export type CauseArea = "education" | "environment" | "health" | "animal_welfare" | "disaster_relief"
  | "digital_inclusion" | "community" | "arts_culture" | "sports";
export type Mode = "onsite" | "remote" | "hybrid";
export type Days = "weekdays" | "weekends" | "any";
export type TravelRadius = "district" | "state" | "remote_only";
export type PayPref = "unpaid_only" | "stipend_ok" | "paid_only" | "any";
export type Assurance = "verified_poster" | "unverified_poster";

export interface Poster { id: string; name: string; kind: PosterKind; verified: boolean; badge: string }

export interface ProjectInfo {
  pay_kind: PayKind;
  pay_amount_inr: number | null;          // set for stipend and paid
  cause_area: CauseArea | null;
  mode: Mode;
  schedule: { start: string | null; end: string | null; hours_per_week: number | null; days: Days };
  review_flags: string[];                 // e.g. ["possible_unpaid_labour"]; poster/admin only
}

export interface Match {
  score: number;                          // 0..100
  parts: { skills: number; interests: number; availability: number; location: number }; // max 40/20/20/20
  reason: string;                         // one plain sentence
  skip_reason: string | null;             // set when a hard rule fails
}

// Opportunity (existing type) changes:
//   type is always "project"; lane is always "native"; comp is null (use project.pay_*);
//   org gains kind and badge (same as Poster); new fields:
//   poster: Poster; project: ProjectInfo; match?: Match (present for role person)

export interface Profile {
  district: string | null; state: string | null;
  interests: CauseArea[];
  availability: { hours_per_week: number; days: Days; dates: string[] };
  travel_radius: TravelRadius;
}
// Me gains: profile: Profile
// PUT /me/profile  body: Partial<Profile>  -> Me

// Mandate changes: types -> causes: CauseArea[]; comp_floor removed; new pay_pref: PayPref.

// Digest changes: ready_pack removed; new interview_suggested: Pick[]; teen_suggested: Pick[] (teens only).
// Pick gains: pay_kind: PayKind; poster: Poster; match: Match; approval_reason: string | null.

export interface InterviewQuestion {
  id: string; text: string;
  suggested: string | null;
  source: "profile" | "credential" | "none";
  answer: string | null;
}
export interface Interview {
  id: string; opportunity_id: string;
  status: "open" | "drafted" | "applied" | "sent_to_parent" | "abandoned";
  questions: InterviewQuestion[];         // 3..5, only the ones still to ask
  skipped: { text: string; answered_by: string }[];
  draft: { lines: { text: string; fact_ids: string[]; answer_ids: string[] }[]; dropped: { text: string; reason: string }[] } | null;
  application_id: string | null;
}
// POST /interviews {opportunity_id}                    -> Interview (409 interview_not_needed for unpaid)
// GET  /interviews/{id}                                -> Interview
// POST /interviews/{id}/answer {question_id, answer}   -> Interview
// POST /interviews/{id}/draft                          -> Interview (status "drafted")
// POST /interviews/{id}/apply                          -> Interview (status "applied" | "sent_to_parent")

export interface HoursEntry {
  id: number; hours: number; note: string | null; date: string;
  status: "logged" | "confirmed" | "edited" | "rejected";
  confirmed_hours: number | null; reason: string | null;
}
// GET  /applications/{id}/hours                 -> { entries: HoursEntry[]; confirmed_total: number }
// POST /applications/{id}/hours {hours, date, note} -> HoursEntry
// GET  /postings/{id}/hours  (poster)           -> { volunteers: { application_id: string; alias: string; name: string | null; entries: HoursEntry[] }[] }
// POST /hours/{log_id}/decide {action: "confirm" | "edit" | "reject", hours?, reason?} -> HoursEntry

// POST /applications/{id}/rating {paid_on_time: boolean | null, as_described: boolean, felt_safe: boolean, note?} -> { ok: true }

// GET  /orgs/mine -> Poster & { verified_by: string | null }
// POST /orgs/mine/verify {method: "email_domain" | "darpan", value: string} -> Poster & { verified_by: string | null }

// POST /postings {title, description, cause_area, pay_kind, pay_amount_inr?, mode, district?, state?,
//                 start, end, hours_per_week, days, team_min?, team_max?, roles?, skills, min_age, hazardous}
//   -> { id: string; status: "published" | "held" | "blocked"; reasons: string[]; review_flags: string[] }

// GET  /admin/review -> { held: { opportunity: Opportunity; reasons: string[] }[];
//                         posters: { poster: Poster; ratings: number; not_paid_on_time: number; not_as_described: number; felt_unsafe: number; notes: string[] }[] }
// POST /admin/review/{opportunity_id}/decide {action: "approve" | "keep_hidden", reason?} -> { status: string }

// Credential / IssuedCredential gain:
//   confirmed_by: { kind: PosterKind; verified: boolean; badge: string }
//   assurance: Assurance; team_role: string | null; hours: number
// POST /credentials body changes to {application_id, achievement, skills, team_role?} (hours come from confirmed logs)

// TeamsResult: `teams` stays string[][]; new `members: {id, person_id, role}[][]` and `role_coverage: "full" | "partial"`.
//   POST /teams/form body: {opportunity_id} (poster or organiser of that project; teams come from its accepted volunteers).
// GET /credentials/{id} returns the signed document with confirmed_by, assurance, team_role, hours added BESIDE it (not
//   signed). Never send that object to POST /verify/credential expecting the extras to be checked; the QR link
//   (public_verify_url) carries only the clean signed document.
// GET /postings/{id}/hours: `name` is always null (no API shows volunteer names to posters); show the alias.
// GET /analytics/coverage gains by_cause: { rows: { cause, volunteers, projects, projects_per_100_volunteers, flag }[],
//   min_people, gap_below, causes_total, causes_shown, causes_suppressed, projects_without_a_listed_cause }
//   (causes with fewer than 10 interested volunteers are suppressed).
// More v3 error codes: rating_not_allowed (409), paid_on_time_required / paid_on_time_not_applicable (422),
//   no_confirmed_hours (409), not_enough_accepted (409), domain_not_accepted / darpan_format / method_not_allowed (422),
//   hours_required / reason_required (422), not_held (409), interview_not_needed (409), consent_not_approved (409).
// Behaviour notes: a person's feed leaves out projects that fail a hard rule, and `total` counts only what is listed;
//   GET /opportunities/{id} returns 404 for a held project unless you are its poster or an admin; pay_pref
//   "paid_only" means stipend or paid, "stipend_ok" means unpaid or stipend.
// ApplicationRow gains pay_kind, team_role, confirmed_hours, parent_pending: boolean.

// Parent approves one specific stipend/paid project (public, same token as the consent link; 409 consent_not_approved
// until the account itself is approved):
// GET  /consents/link/{token}/projects -> { consent_id, projects: { application_id, opportunity_id, title, poster: Poster,
//                                           pay_kind, pay_amount_inr, note }[] }
// POST /consents/link/{token}/projects/{application_id}/decide {approve: boolean}
//        -> { application_id, state: "submitted" | "skipped", approved, ledger_seq }   (404 if nothing is waiting)
// On the parent page ("Projects waiting for you") show each project with its pay and "Payment goes to your account",
// then Approve (the application is sent to the poster) or Decline (it is withdrawn from the teen's list with the
// reason "parent declined this project"). A teen's interview Apply creates the application in `needs_approval` with
// `parent_pending: true`, which is what /parent-approval lists.
```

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
| `accent` / `accent-dark` / `accent-soft` | `#0b6b5f` / `#084f46` / `#e2f0ec` | primary actions, "verified", "chain intact", Unpaid chip |
| `warn` / `warn-soft` | `#a15c07` / `#fcf1de` | "simulated", "needs approval", "held for review", untrusted-after-break |
| `danger` / `danger-soft` | `#b42318` / `#fceceb` | scam, tampered, invented skills |
| `info` / `info-soft` | `#1f4e8c` / `#e6eef8` | blind-review banner, notes, Stipend / Paid chips |

Component rules:
- **Poster badge** on every project: verified badges use accent with a check icon; "(not verified)" badges use muted
  with no check. Never style an unverified poster like a verified one.
- **Pay chip** on every project: Unpaid (volunteer) / Stipend: Rs N / Paid: Rs N. Format rupees with Indian grouping (Rs 3,000).
- **Match bar**: four segments in fixed order Skills, Interests, Time, Place, each proportional to its max (40/20/20/20).
- Badges for source strength everywhere a fact appears: Verified credential (accent), Document (info), Self-claim (muted).
- Credential cards show the confirmer line and the assurance chip.
- Every score is shown with its range (e.g. "58%, likely 55% to 61%"). Never a bare number for a prediction.
  (The match score is a rule-based score, not a prediction; show it as "Match 82/100".)
- Labels **measured / synthetic / simulated** on every metric that has one; the seeded projects are synthetic, so the
  feed footer says "Demo projects are synthetic."
- Reviewer screens show aliases (C-XXXXX), never names or ids.
- Icons from lucide-react only. No emoji in the UI.
- Accessibility: WCAG AA contrast, visible focus rings, buttons are `<button>`, every input has a label, `aria-pressed` on
  toggles, the interview stepper announces "Question N of M", motion kept short and respectful of `prefers-reduced-motion`.

---

## 8. Copy rules (never break these)

- Plain English, sentence case, short sentences. Explain AI output in one line a 16-year-old understands.
- Say "project", "poster", "volunteer". Never "job", "internship", "employer", "candidate" (except the alias label),
  "salary" or "hire".
- **Never claim:** real-world lift from simulated data; that a qualifying % is a guarantee or calibrated on real
  outcomes; "certified" credentials (say "signed" and "self-validated"); a real DigiLocker or NGO Darpan integration
  (the Darpan check is a labelled mock); vendor marketing numbers as fact; that DPDP gives an automated-decision right;
  any government endorsement.
- The agent never rejects: write "the agent recommended", "you chose". Only a person declines, with a reason.
- The agent never sends a paid or stipend application by itself: "Nothing is sent until you press Apply."
- Simulated things carry a visible "Simulated" label (Gate Room, simulated pools).
- Aadhaar: only the masked number, and "test data" on demo QRs.
- Say what is estimated: "an estimate; nothing was changed on your real application".
- Unverified posters: state the consequence plainly ("Under-18s will not see this project").

---

## 9. Run it locally

```
# backend (from the repo root), on branch projects
git checkout projects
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
- No public poster reviews, no chat between volunteers and posters, no payments inside the app (payment happens
  outside SevaSetu; we only show the stated amount and the "paid on time" rating).
