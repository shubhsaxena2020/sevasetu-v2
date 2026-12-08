# SevaSetu (repo `sevasetu-v2`)

**Do the work. Keep the proof.** SevaSetu is an independent site where anyone can post a **project** (a
government body, an NGO, a school or college, a company, or an individual) and young people aged 15 and over
find, join and finish it. A project is unpaid (volunteering), carries a stipend, or is paid, with the amount
stated up front. Matching uses the four things UC16 names: skills, interests (cause areas), availability and
location. Every finished project leaves the volunteer with poster-confirmed hours and a signed credential that
names who confirmed it, which anyone can check by QR. A Career Agent finds projects and prepares applications
under rules the volunteer sets and cannot claim anything their facts do not support; a Ranking Agent helps
posters shortlist blind and never declines anyone itself; a Team Agent forms teams with roles.

Built for AI Kaushal 2026 (InMobi, UC16: AI Youth Volunteer and Community Project Matcher, IIIT Lucknow).
All people, organisations and applications in the demo are synthetic.

## The problem

- A young person needs experience to get experience. Volunteering is real work that leaves no record
  anyone trusts, so the first paid role stays out of reach.
- Organisers cannot easily find suitable volunteers, form balanced teams, verify contributions or
  recognise them.
- Automated tools that tailor resumes or screen applicants can invent claims, copy bias from names and
  colleges, or be steered by hidden text. Applicants cannot see why they lost.

## 60-second demo walkthrough

The full click path is in [docs/DEMO-RUNBOOK.md](docs/DEMO-RUNBOOK.md); the plain-words story for the team is
in [PR.md](PR.md). The short version:

1. **Blind ranking (poster).** Gomti Reading Circle, a verified NGO, posted a stipend project (Rs 3,000) with 40
   applicants. They are ranked with evidence quotes; one resume with hidden text aimed at the ranker is held.
   "Run name-swap probe": our ranker moves nobody; a deliberately leaky baseline moves most of the pool.
2. **Human decides.** The poster shortlists five and declines Aarti (16) with a required reason code. The
   agent only recommends.
3. **Coach.** "Why not selected?" shows her gaps and a group view of the shortlist. Linking one verified
   credential re-runs the same ranker on a sandbox copy: 58% to 74% (range 71% to 77%).
4. **Her agent.** She is 16, so the agent only suggests (each with a match reason) and explains every skip.
   For a stipend project it runs the **application interview**: a few questions with suggested answers from
   her profile, a truth-gated draft, and the result goes to her parent, not the poster.
5. **Proof and teams.** Awadh Code Club (verified institution) confirms her logged hours, the Team Agent makes
   her the Designer in a team of 4, and a signed credential ("Confirmed by a verified institution") is issued
   with a QR that opens the public verifier. "Tamper test" turns the exact edited ledger entry red.
6. **Safety.** The admin's review queue holds a company's "unpaid" website build as possible unpaid labour.
   In the Gate Room, model A passes the pre-registered gates and a human approves it; model B is more
   accurate but fails the fairness gate and cannot be approved (simulated, and labelled so).

## What is actually AI, and what is rules

| Part | How it works | Uses an LLM? |
|---|---|---|
| Ranking score and "qualifying %" | Weighted sum of per-criterion evidence (verified > document > self-claim), then isotonic calibration. `engines/ranker.py`, `engines/calibration.py` | No. Deterministic code. |
| Evidence extraction for ranking | An LLM may fill met / partial / no / unknown with a quote; plain code rejects any quote that is not a substring of a cited fact, and falls back to a keyword extractor on any failure. `engines/llm_evidence.py`, `engines/evidence.py` | Optional, with deterministic fallback |
| Blind ranking and name-swap probe | The ranker's only input is the evidence list; the probe rotates names, gender and college and ranks again. `engines/fairness.py` | No |
| Prompt-injection and hidden-text guard | Regex phrase lists plus PDF checks (matching colour, tiny font, off-page, invisible render mode, metadata). `engines/guard.py` | No. High precision by design; it is not a general classifier. |
| Truth gate | Checks numbers, years, skills, organisations and qualifiers in each tailored bullet against the facts it cites. `engines/truth_gate.py` | No. It verifies LLM output. |
| Resume / cover-note tailoring | Generator proposes `{text, fact_ids}` lines; the truth gate drops unsupported ones. Without a model a template that quotes facts is used. `agents/tailor.py` | Optional, with deterministic fallback |
| Resume parse (judge's own PDF) | Guard first, then layout blocks, then an LLM extraction grounded by code in the blocks it cites; rule-based extractor when no model. `agents/resume_parse.py` | Optional, with deterministic fallback |
| Matching | Skills 40 + interests 20 + availability 20 + location 20, plus hard rules (schedule, travel radius) and one plain reason sentence. `engines/match.py` | No |
| Career Agent and mandate | Match score, then a policy engine in plain code (age, causes, pay preference, caps, poster verification, duplicates), then expected-value selection. Auto-applies only to unpaid projects from verified posters, for adults; everything else waits for the person. `agents/career.py`, `engines/policy.py` | No |
| Application interview | 3 to 5 questions from a fixed bank with suggested answers from the profile; answers are self-claims for that draft only; the truth gate checks the draft. `agents/interview.py` | No |
| Unpaid-labour check | Rules for unpaid projects from companies that look like regular commercial work; flagged projects are held for admin review. `engines/labour.py` | No |
| Scam Shield | Regex rules for fees, ID/OTP requests, chat-app-only contact, earn-per-day pitches, free-mail companies, prompt injection in the posting, pay far above benchmark. Rules only; no classifier. `engines/scam.py` | No |
| De-duplication | Exact key, then MinHash-LSH confirmed by Jaccard. `engines/dedup.py` | No |
| Rejection Coach | Own gaps, privacy-gated group view (k >= 5, else synthetic from the rubric), counterfactuals re-scored with the same ranker. `agents/coach.py` | No |
| Team Agent | OR-Tools CP-SAT with consent, size, role coverage, shared language and under-18 rules. `engines/teams.py` | No |
| Skill gaps and coverage map | Greedy weighted set cover over the skill-to-posting graph; district supply/demand with small cells suppressed. `engines/skillgap.py`, `engines/coverage.py` | No |
| Credentials and ledger | Ed25519 signatures over canonical JSON; SHA-256 hash chain and Merkle root. `engines/ledger.py` | No |
| Gate Room (learning loop) | LightGBM LambdaRank candidates trained on **SevaSim**, a seeded simulator, with off-policy estimates checked against simulator truth. `sim/`, `learning/` | No. **Simulated data only.** |

Where the data comes from:

- **Projects** are synthetic: about 800 across five poster kinds, nine cause areas and Uttar Pradesh
  districts (Lucknow heaviest), roughly 70% unpaid, 20% stipend, 10% paid (`seed/projects.py`). Real public
  datasets (licences in [data/ATTRIBUTION.md](data/ATTRIBUTION.md)) are used only for evaluation, for example
  the guard on real listings. The app does not fetch or scrape anything at runtime.
- **People, applications and organisers** are synthetic (personas are derived from a synthetic persona
  dataset; the 15-17 band is made by re-ageing 18-21 personas).
- **Applicant pools, shortlists and "outcomes"** for calibration and the Gate Room come from SevaSim. None
  of it is a real hiring outcome.
- **LLM calls** go through one OpenAI-compatible client (`backend/src/sevasetu/llm.py`) with record/replay,
  schema validation and a per-run budget. The repository ships no recorded responses
  (`backend/llm_cache/` is empty), so with the default `LLM_MODE=replay` every LLM step takes its
  deterministic fallback. Set `SEVASETU_LLM=live` (see `scripts/dev-env.sh`) and point it at any
  OpenAI-compatible endpoint to exercise the model paths.

## Features

### For the volunteer (age 15+)

- **Project feed** with poster badge (Verified NGO, Verified institution, Individual (not verified)...), pay
  (unpaid / stipend / paid, amount up front), cause area, mode, schedule, team roles, and a match score out of
  100 split into skills, interests, availability and location, with one plain reason. Filters for pay, cause,
  mode and poster kind. Duplicates collapse to one card.
- **Profile**: interests (nine cause areas), hours per week and days, home district, travel radius.
- **Career Agent with a mandate**: causes, pay preference, minimum match, daily / weekly / per-poster caps,
  locations, excluded posters, expiry. Each run returns applied / needs your approval / interview suggested /
  skipped (teens: suggestions only), every skip with a reason. Duplicate clicks give one application.
- **Application interview** for stipend and paid projects; nothing is sent until the volunteer presses Apply
  (a teen's goes to the parent).
- **Agent X-ray.** Each step is stored and shown with tokens, latency and estimated cost.
- **Truth-gated tailoring and "the trap".** An unguarded baseline invents a missing skill (flagged by the same
  gate); our agent refuses and points to a project that would earn it.
- **Rejection Coach.** Gaps, the group view, cheapest fixes, and a live re-rank (58% to 74%), always with a range.
- **Hours log and private poster ratings.** The volunteer logs hours; only poster-confirmed hours reach a
  credential. After a project they can rate the poster (paid on time, as described, felt safe); only admins see it.
- **Skill gaps** and a **Passport** of credentials and facts, each credential naming its confirmer and team role.
- **Teens 15-17.** A parent approves the account through a signed one-time link with an Aadhaar Secure QR check
  (only the masked number is stored), and separately approves each stipend or paid project, whose payment goes to
  the parent. Teens never see unverified posters or hazardous projects (18+, also a database CHECK).

### For the poster (government, NGO, institution, company, individual)

- **Post a project.** Pay must be stated; Scam Shield blocks fee requests; the unpaid-labour check holds
  suspicious "unpaid" company work for review.
- **Get verified** by official email domain, or NGO Darpan ID (a labelled mock check in the demo). Individuals
  cannot be verified, and unverified posters never reach under-18s.
- **Blind ranking** with per-criterion evidence, a calibrated estimate with a range, and "why not ranked higher".
- **Human-only decline.** The agent recommends; decline needs a human and a reason code (state machine and a
  database CHECK both refuse an agent decline).
- **Name-swap probe and ingest guard** on every pool.
- **Confirm hours and issue a credential.** The credential states who confirmed it and their verification
  level; rankers count proof from unverified posters like a document, not as verified.
- **Team Agent.** Teams from accepted volunteers with the project's roles, balanced skills, shared language,
  and under-18 rules; repair after a dropout.
- **Coverage map** by district and by cause area, with small cells hidden.

### For the platform admin

- **Review queue** for held projects and for posters with repeated bad private ratings.

### Trust layer (platform)

- **Signed credentials.** Ed25519 over canonical JSON, shaped like W3C VC 2.0 / Open Badges 3.0, labelled
  "self-validated", not "certified".
- **Hash-chained ledger** of commitments (no personal data), append-only in Postgres (triggers refuse
  UPDATE and DELETE), with a Merkle root. The tamper test edits an in-memory copy and shows which entry
  verification flags.
- **Public in-browser verifier** at https://volunteer-verify.vercel.app (`verify-web/`). The credential
  rides in the URL fragment, so it is never sent to a server; the page has a strict CSP with no network
  access.
- **Rust CLI verifier** (`verify-cli/`, binary `sevasetu-verify`) that gives the same answer offline.
- **Gate Room.** Candidate models are judged against pre-registered gates (NDCG@10 lift at least 5%,
  exposure parity at least 0.8, doubly-robust estimate not below baseline) and a human must approve. A
  candidate that fails a gate gets a 409 on approve.
- **Eval dashboard.** "Run eval now" recomputes the table below (about five seconds on the dev laptop).

## Measured results

Source of each number is `backend/eval_out/results.json` (generated 2026-12-08, 5.16 s run; regenerate with
`uv run python -m sevasetu.eval.run_all --out eval_out/`; the folder is git-ignored, so a fresh clone must
run it). Labels: *synthetic* = inputs generated by us, *simulated* = from the SevaSim simulator,
*measured* = real code on deterministic data. None is a real-user outcome.

| Metric | Result | n | Label |
|---|---|---|---|
| Truth gate catch rate on planted fabrications | 91.3% (95% CI 85.7% to 94.9%) | 150 | synthetic |
| Truth gate false flags on faithful bullets | 0.0% | 150 | synthetic |
| Matching NDCG@10, ours vs keyword vs random | 0.894 vs 0.808 vs 0.239 | 120 users | simulated |
| Matching precision@5, ours vs keyword vs random | 0.797 vs 0.705 vs 0.132 | 120 users | simulated |
| Applications per shortlist, spray vs mandate | 1.41 vs 1.18 (47% fewer applications, 63.5% of shortlists kept) | 120 users | simulated |
| Hidden-text guard on planted PDFs | precision 1.00, recall 1.00 | 40 PDFs | synthetic |
| Name-swap, max rank change, blind vs naive baseline | 0 vs 13 (0 vs 31 of 40 applicants moved) | 40 | measured |
| Credential verification (signature and ledger proof) | 0.285 ms median, 0.43 ms p95 | 200 | measured |
| Ranking a pool of 40 | 146 ms wall time | 40 | synthetic |
| Estimated model cost per tailored application / per ranked pool | Rs 0.0127 / Rs 0.3188 | 5 / 40 | synthetic |

Notes on these numbers:

- The fabrication templates in the truth-gate test are ours. It shows the gate works on those kinds of
  lie, not on every possible lie. The 8 stored misses (inflations written in words, unknown employers) are
  listed in `results.json`.
- The matching and spray results share one skill taxonomy with the simulator, so part of the advantage is
  knowing related skills are related. Not a real-user result.
- The cost row did not call a model: tokens are estimated as characters / 4 at a default price table, so
  treat it as an order of magnitude. The pitch deck quotes about Rs 0.07 per tailored application from five
  live calls; that run is not in the stored eval file.
- The name-swap probe in the poster console runs on the demo posting; the demo runbook records 34 of 40
  moved and a biggest jump of 10 places for the naive baseline, while the stored eval pool gives 31 of 40
  and 13. Both show our ranker at 0. The naive ranker is a labelled strawman.
- The planted-attack guard set was written by the same people as the detector, so it shows coverage of known
  techniques, not independent accuracy. The comparison on a public injection dataset is skipped in the
  stored file because the dataset was not present.
- Gate Room (seeded, simulated, from the demo run; rerun from the UI or `POST /gate/run`): candidate A
  NDCG@10 0.781 vs baseline 0.689 (+14.2%), exposure parity 0.96; candidate B NDCG@10 +16.7% but exposure
  parity 0.40, blocked. Source: the pitch deck content and the demo runbook; these values are not in
  `results.json`.
- The coach's 58% to 74% is asserted by `backend/tests/test_demo_story.py` on the seeded demo data.

## Honest limits

- **Credentials are self-validated, not certified.** We are the issuer; nobody has certified us. The
  default key is a clearly labelled development key unless `SEVASETU_ISSUER_SEED` is set, and the issuer id
  `did:web:sevasetu.example` is a placeholder.
- **Aadhaar data is test data.** The Secure QR check verifies a payload signed with our own test key, and
  every result is marked `test_data`. There is no UIDAI or DigiLocker integration; production would need
  onboarding. Email delivery of the parent link is not wired; the API returns the link.
- **Simulated results are not real-world lift.** The Gate Room, calibration of "qualifying %", and the
  matching and spray comparisons all run on a simulator. The qualifying % is an estimate, never a guarantee.
- **Projects and posters are synthetic.** There is no real marketplace traffic. Poster verification by
  email domain is a format and domain check (no email is sent), and the NGO Darpan check is a mock.
- **The approved Gate Room model is not served.** Approving a candidate records the decision (model card
  status and a ledger entry); the ranker that scores applicants is the deterministic one (`ranker-det-1`).
- **Erasure covers identity, not everything.** Name, email, phone and college go into an identity vault
  encrypted with a per-person key (`engines/vault.py`, `PUT /me/identity`); `POST /me/erase` destroys that
  key, so the vault row can never be read again and the ledger stays valid. Facts, applications and
  credential claims are not encrypted by that key: credential claims are stored in the credentials table in
  the clear. The demo seed has no vault rows until a person saves their identity.
- **Poster decisions are not in the hash chain.** They are kept in the append-only event log and
  reviewer-action rows. The ledger's `decision` kind is used for model approvals.
- **No payments inside the app.** Pay is stated on the project and the parent approves teen payouts, but money
  moves outside SevaSetu; the private "paid on time" rating is how we learn about it.
- **Under-18 events are excluded from training.** Events about under-18s are flagged and the training
  loader drops them. This is enforced for the simulator-backed learning loop; there is no production
  training pipeline.
- **The verifiers check credentials, not the chain.** Neither the browser verifier nor the Rust CLI checks
  the ledger chain or Merkle proofs; that runs server-side at `GET /ledger/verify`. The browser verifier is
  plain JavaScript, not WebAssembly, and ships a fixed list of issuer public keys.
- **The injection detector is rule-based:** high precision, limited recall on unseen phrasing.
- **Small-sample checks are small.** Nothing here replaces an audit of a real hiring pipeline.
- Hazardous work is 18+ following the Child and Adolescent Labour Act as we understand it; hour caps in the
  Rules have not been checked against the Gazette and are not implemented.

## Quick start

Requirements: Docker, Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22. The seed database dump
(`data/seed.dump`) is git-ignored; without it you can still run the tests, but `scripts/demo-reset.sh`
needs it (set `SEED_DUMP=<path>`).

```bash
# 1. Postgres 16 + pgvector (and Jaeger)
cp infra/.env.example infra/.env        # then set POSTGRES_PASSWORD in infra/.env
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d db

# 2. Backend
source scripts/dev-env.sh               # DATABASE_URL, pinned demo clock, LLM_MODE=replay
cd backend
uv sync --python 3.13
uv run alembic upgrade head

# 3. Demo data (needs data/seed.dump), then the API on 8010
cd ..
scripts/demo-reset.sh sevasetu_demo     # add --skip-gate to skip the one-minute Gate Room run
export DATABASE_URL="${DATABASE_URL%/*}/sevasetu_demo"
cd backend && uv run uvicorn sevasetu.api.app:app --port 8010

# 4. Frontend (new terminal)
cd frontend && npm install && npm run dev -- --port 5173 --strictPort
```

`scripts/dev.sh` starts the same stack against the default database. Open http://localhost:5173 and choose a
persona in the sidebar. OpenAPI docs are at http://localhost:8010/docs. Port 8010 is used because 8000 was
taken on the demo laptop.

Demo personas (sidebar, backed by `POST /auth/demo-token`, which is on unless `SEVASETU_DEMO_AUTH=0`):

| Persona | Role | Use it for |
|---|---|---|
| Aarti | Volunteer, 16, Lucknow | Feed, agent suggestions, application interview, coach, trap, hours |
| Kabir | Volunteer, 17, needs parent approval | Parent approval flow |
| Gomti Reading Circle | Poster (verified NGO) | Blind ranking, name-swap probe, post a project |
| Awadh Code Club | Organiser (verified institution) | Confirm hours, Team Agent, credentials, ledger |
| Platform admin | Admin | Review queue, Gate Room, eval dashboard, coverage |

The pinned demo date is 2026-12-09 (`SEVASETU_NOW`). Reset the demo database before each run-through,
because the story changes data.

## Repository map

```
backend/            Python 3.13 FastAPI app (src/sevasetu), Alembic migrations, tests
  src/sevasetu/
    domain/         Pydantic contracts, application state machine, eligibility
    engines/        ranker, match, truth gate, guard, policy, scam, labour, dedup, teams, ledger, fairness, skillgap, coverage, vault
    agents/         career, coach, tailor, interview, resume_parse
    api/routes/     opportunities, profiles, applications, interviews, postings, hours, orgs, admin, consent, proof,
                    tailor, tools, gate, evals, analytics, console
    sim/, learning/ SevaSim simulator, off-policy estimates, Gate Room
    seed/           builds the seeded world (synthetic people; projects.py adds the v3 projects and posters)
    eval/           eval suite (run_all.py) and guard eval
frontend/           Vite + React + TypeScript + Tailwind app
verify-web/         static public credential verifier (deployed to Vercel)
verify-cli/         Rust offline verifier (sevasetu-verify)
infra/              docker-compose: Postgres 16 + pgvector, Jaeger
scripts/            dev-env.sh, dev.sh, demo-reset.sh, fetch_datasets.sh
data/               dataset manifest and attribution (raw data and dumps are git-ignored)
docs/               CONCEPT-PROJECTS.md, FRONTEND-BRIEF.md, DEMO-RUNBOOK.md, ARCHITECTURE.md
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for diagrams of the request path, the application state
machine, data protection and credential verification.

## Tests

```bash
# Backend. The database and API tests need a migrated Postgres and skip without one.
# TEST_DATABASE_URL is truncated by the API tests: use a throwaway database.
source scripts/dev-env.sh
docker compose -f infra/docker-compose.yml exec -T db psql -U sevasetu -d postgres -c "CREATE DATABASE sevasetu_test"
export DATABASE_URL="$TEST_DATABASE_URL"
cd backend && uv run alembic upgrade head && uv run pytest -q

# Public verifier
cd verify-web && npm test

# Rust verifier (shares test vectors with the Python engine)
cd verify-cli && cargo test
```

CI (`.github/workflows/ci.yml`) runs on every push: the backend migrations (including a downgrade/upgrade round
trip) and pytest (276 tests collected, 275 pass and 1 skips without the full world), the Rust verifier's tests,
and the browser verifier's tests.

## Team

Shubh Saxena, Shikhar, Kartik, Sugandhi Agarwal.
