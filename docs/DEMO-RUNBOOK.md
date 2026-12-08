# Stage demo runbook (3 minutes)

Every label below was checked against the frontend code (`frontend/src/routes.tsx` and `frontend/src/pages/`).
Personas are in the sidebar under "Demo persona". The pinned demo date is 2026-12-09.

## Pre-show checklist

Run these once, before you go on stage. Use a dedicated demo database so the live one is never touched.

1. Reset the demo database. This restores the seed, applies the demo patch, adds ledger history and runs the
   Gate Room evaluation once, so the page opens with results instead of "No run yet" (takes about a minute and a half):

   ```
   scripts/demo-reset.sh sevasetu_demo
   ```

   Use `--skip-gate` to skip the evaluation run (the Gate Room will then show "Run evaluation", which takes 37 to 60 s live).
   The script refuses the database named `sevasetu` unless you add `--force`. It needs `data/seed.dump`
   (git-ignored; set `SEED_DUMP=<path>` if it is not in this checkout).
2. Start the API against that database. From the repo root:

   ```
   source scripts/dev-env.sh
   export DATABASE_URL="${DATABASE_URL%/*}/sevasetu_demo"
   cd backend && uv run uvicorn sevasetu.api.app:app --port 8010
   ```

   (`scripts/dev.sh` starts the stack against the default database; for the stage use the commands above plus step 3.)
3. Start the frontend: `cd frontend && npm run dev -- --port 5173 --strictPort`.
4. Open http://localhost:5173 in the browser, full screen.
5. Pick the persona **Gomti Reading Circle** in the sidebar. The Poster console opens on the
   "Design 10 Instagram posts for a community library" posting.
6. Quick check: the posting card shows 40 applicants; Platform admin, then Gate Room, shows results (not "No run yet").
   Switch back to Gomti Reading Circle.

Reset again before every run-through. The story changes the data (shortlists, a decline, a credential, a consent),
and issuing the same credential twice is refused.

## The story

### 1. Poster ranks blind (persona: Gomti Reading Circle)

1. Sidebar, Poster group, **Poster console**. The first posting card is selected (40 applicants, rubric badge).
2. The "Ranked applicants" list loads on its own. If it is empty, press **Rank applicants**.
3. Point at the blue "Blind review" banner: names, gender, photo, college, graduation year and city are stripped; the
   poster sees an alias, evidence and a range.
4. Point at the red banner: one application contained hidden text aimed at the ranker. It is held and flagged, and the
   score came from the visible evidence only. Its row is open and shows "Hidden text / prompt injection detected, held".

### 2. Name-swap probe

1. In the "Blind probe: swap the names, does the ranking move?" card press **Run name-swap probe**.
2. Read the two tiles: "Our blind ranker" **0 of 40 moved**; "A naive ranker that reads the name" **34 of 40 moved**,
   biggest jump **10 places**.

### 3. Shortlist the top 5 first

Do this before declining anyone, so the coach in step 5 can compare Aarti with real shortlisted people.

1. In the ranked list, rows 1 to 5 (rank badge on the left). On each row press **Shortlist**.
2. Each row then shows "Agent recommended ..., you chose shortlist" and the state badge "shortlisted".
   Do not shortlist the held (hidden-text) application.

### 4. Decline Aarti, with a reason

1. Find the row with alias **C-4608D** (that is `alias("app-demo-gig-p-aarti", 1)`). Scroll down or press its chevron to show its evidence.
2. Press **Decline**. In the menu showing "Reason code (required)" choose **A must-have criterion is missing**.
3. Press **Confirm decline**. The row says "you chose decline", and the line under the buttons says the reason is
   logged and shown to the applicant.

### 5. Aarti sees why (persona: Aarti)

1. Sidebar persona **Aarti**. Sidebar, Seeker group, **Applications**.
2. On the gig application row press **Why not selected?** (it only appears after the decision).
3. The coach page "Why not selected?" shows "Where you stand": **58%** estimated chance, with a range. Below it
   "What shortlisted applicants had" shows "Group view of 5 shortlisted people" (group shares only, never one person's profile).
4. Under "Cheapest changes that would help" find the card with the "Verified credential" badge and press
   **Link this verified credential**.
5. The number counts up from 58% to **74%**, with "Likely range 71% to 77%". Say it out loud: an estimate, and
   nothing was changed on her real application.
6. Optional, if time allows: the "Try adding keywords instead" box shows that unverified keywords barely move the number.

### 6. Aarti's agent

1. Sidebar, **My agent**. Press **Run my agent**.
2. The summary reads **3 applied, 7 need your approval, 14 skipped** ("Skipped, with reasons"). Open
   "Skipped, and why" if asked.
3. Scroll to **Agent X-ray**: tokens, latency, cost and the steps, including "Policy checks, one per candidate".
   Press that row to open it.

### 7. Organiser issues a credential and tests the ledger (persona: Awadh Code Club)

1. Sidebar persona **Awadh Code Club**. Sidebar, Platform group, **Proof ledger**.
2. Under "Confirm a contribution" leave the prefilled values (Volunteer "Aarti, 16", "Weekend coding-for-kids drive,
   Awadh Code Club", 6 hours, "Scratch, teaching") and press **Confirm and issue credential**.
3. On the right: "Signed and added to the ledger as entry #N" and a QR code. Click the QR to enlarge it
   ("Scan to verify"); a judge can scan it on a phone. Close with the X.
4. In "Ledger chain" the banner reads "Chain intact". Press **Tamper test**. The banner turns red:
   "Chain broken at entry #N", the tampered entry is marked, and later entries are "untrusted after the break".
   Press **Restore and re-verify** to go back to "Chain intact".

### 8. Platform admin: the Gate Room (persona: Platform admin)

1. Sidebar persona **Platform admin**, then **Gate Room**. The yellow "Simulated" banner is on purpose:
   everything here comes from the simulator with synthetic users.
2. The results from the pre-show run are already on the page. Under "Candidates":
   - **Candidate A** passes all gates: NDCG gain **+14.2%**, exposure parity **0.96**. Press **Approve (human)**.
   - **Candidate B** shows **BLOCKED** (exposure parity **0.40**). Higher accuracy does not buy an exemption.
     You can press **Try to approve anyway** to show the refusal.
3. "Offline estimate vs the simulator's truth" shows the estimate and the true value side by side.
4. If the page says "No run yet", press **Run evaluation** and talk while it runs (37 to 60 s).

### 9. The trap (persona: Aarti)

1. Sidebar persona **Aarti**, then **The trap**.
2. The page shows a posting Aarti does not fit and the skills it asks for. Left side, "Plain AI": the invented skills are
   marked in red and the badge counts the unsupported lines. Right side, "Our agent": it only claims what her facts
   support, lists "Not claimed", and points to something to earn instead ("Earn it instead").
3. **Run it again** re-runs both.

### 10. Kabir and parent approval (persona: Kabir)

1. Sidebar persona **Kabir** (age 17). Sidebar, **Parent approval**.
2. If the page shows "Ask a parent to approve": type any email like `parent@example.com` and press **Send approval request**.
   After a demo reset it usually opens on "Waiting for parent" with no link box: use "Send a new link" with an email.
3. The page shows "Waiting for parent". Press **Open as the parent** (opens a new tab; email is not wired in the demo).
4. In the parent tab: "Your child (17) is asking you to approve their account". Press **Use a test QR** under
   "Your Aadhaar QR", then **Use a test QR** under "Your child's Aadhaar QR". Then **Yes, I approve**.
5. Back in the first tab, within a few seconds, the page switches to approved on its own (it checks every 3 s).

## Backup video

If the live demo fails, play `ai-kaushal-research/sevasetu-v2/video/backup-demo.mp4` (4:47, chapters in
`chapters.txt`). Re-record after any UI change: reset a separate DB, start the API on 8020 and Vite on 5180, then
`python scripts/record_backup_video.py --out video --slow 0.8` (full steps in the script's docstring).

## If something breaks

- **Reload the page.** It is safe at any point. The frontend signs the persona in again on a 401 and retries.
- **Blank page or "Could not sign in the demo persona"**: the API is still starting or is down. Check that the
  terminal with uvicorn on port 8010 is alive, then reload (sign-in retries for about 15 s).
- **Wrong or messy data after a rehearsal**: stop the API, run `scripts/demo-reset.sh sevasetu_demo`, restart the API.
- **"This exact contribution was already confirmed"** on the Proof ledger: change the description or hours and issue again.
- **Gate Room says "No run yet"**: press **Run evaluation** and keep talking (37 to 60 s).
- **Slow ranking**: press **Rank applicants** once; do not click repeatedly.
- The AI runs in replay mode (`LLM_MODE=replay`), so no network is needed for the demo.
