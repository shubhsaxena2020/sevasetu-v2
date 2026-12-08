# SevaSetu: what we are building (read this first)

For: Shikhar, Kartik, Sugandhi, and anyone joining the team. Written 8 Dec 2026, after a long Q&A session that
settled the concept with the mentor's feedback. The short technical spec is
[docs/CONCEPT-PROJECTS.md](docs/CONCEPT-PROJECTS.md); this file explains the same thing in plain words.

---

## 1. The problem we are solving

Our problem statement is **UC16, "AI Youth Volunteer and Community Project Matcher"** (AI Kaushal 2026, InMobi).
The official text says:

> Young people often struggle to find community projects that align with their skills, interests, location and
> availability. Organisers also face challenges in identifying suitable volunteers, forming balanced teams and
> tracking individual contributions, making it difficult to recognise and document volunteer experience.
>
> A good solution matches young people with relevant community projects based on their skills, interests,
> location and availability. It helps organisers form teams with complementary abilities, tracks and verifies
> volunteer contributions, and maintains a record of each volunteer's experience to recognise their
> participation and community impact.

Keep those four words in mind: **match, form teams, track and verify, keep a record.** Every feature below maps
to one of them.

## 2. SevaSetu in one paragraph

SevaSetu is an independent website where **anyone can post a project** (a government body, an NGO, a school or
college, a private company, or just an individual) and **young people find, join and complete those projects.**
A project can be **unpaid (volunteering), carry a stipend, or be paid.** Every finished project leaves the young
person with **signed, checkable proof** of what they did. AI agents do the tiring parts (finding the right
projects, applying, ranking applicants fairly, forming teams), but **they cannot lie, and a human always makes
the decisions that matter.**

The one line for judges: **"Do the work. Keep the proof."**

## 3. What changed (and what did not)

| | Before today | Now |
|---|---|---|
| What is listed | 7 types: volunteering, hackathons, competitions, learning, freelance, internships, jobs | **One type: the project** (a piece of work with a start and an end) |
| Money | Salaries, stipends, prizes | Each project is **unpaid, stipend or paid**, amount shown up front |
| Who posts | Organisations | **Government bodies, NGOs, institutions, companies and individuals** |
| Listings from other sites | Shown as "apply on their site" links | **Gone.** Every project is posted on SevaSetu itself |
| Jobs and internships | Included | **Removed** |
| Matching | Mostly skills | **Skills, interests, availability and location** (exactly what UC16 asks) |
| Name | "Ladder (working title)" | **SevaSetu**, with no government branding |
| Agents, architecture, trust layer | | **Unchanged.** Same agents, same backend, same safety features |

There is no government name or logo anywhere. Government bodies can post on SevaSetu like anyone else, but the
site is independent.

## 4. Who uses it

**Volunteers (age 15+, built for 15 to 29).** Make a profile: skills, the causes they care about (education,
environment, health, animals, disaster relief, digital inclusion, community, arts and culture, sports), how many
hours a week they have and on which days, where they live and how far they will travel.

- **Teens (15 to 17)** need a parent's approval before they can apply. The parent approves through a one-time
  link and an Aadhaar QR check; we only ever store the masked number (XXXX-XXXX-1234). Teens never get hazardous
  projects. For a paid or stipend project, the parent approves that specific project and the money goes to the
  parent's account.

**Posters.** Five kinds, each verified differently, and every project shows a badge:

| Poster | How we verify | Badge on their projects |
|---|---|---|
| Government body | Official email domain (.gov.in, .nic.in) | Verified government body |
| NGO | NGO Darpan registration ID (mock check in the demo, labelled) | Verified NGO |
| School / college | .ac.in or .edu.in email | Verified institution |
| Company | Company email domain | Verified company |
| Individual | Phone and email only | Individual (not verified) |

Safety rules for posters:
- **Unverified posters (including every individual) can never reach under-18s.** Teens do not even see their projects.
- **Paid projects must state the amount.** Anything that asks the volunteer to pay a fee is blocked.
- **"Free work" for companies is checked.** If a company posts an "unpaid volunteer" project that is really normal
  commercial work ("build our website for free"), it is flagged as possible unpaid labour and held for review.

**Platform admin.** Approves new AI models (only after they pass fairness checks), reviews flagged posters and
projects, and watches the measured results.

## 5. The AI agents (the heart of the product)

| Agent | Who it works for | What it does |
|---|---|---|
| **Career Agent** | Volunteer | Finds matching projects and applies under rules the volunteer sets (how many per day/week, which causes, pay preference, minimum match). Explains every match and every skip. |
| **Ranking Agent** | Poster | Ranks applicants **blind**: it never sees name, gender, photo, college or city. Every score cites the evidence behind it and comes with a range. It only **recommends**; only a human can turn someone down, and they must give a reason. |
| **Rejection Coach** | Volunteer | After a "no", shows why: the gaps, what the selected group had in common (group view only, never one person's profile), and the cheapest change that would help, **proved by re-running the same ranker** on a copy (demo: 58% goes to 74%). |
| **Team Agent** | Poster | Turns accepted volunteers into balanced teams with the roles the project needs (designer, writer, presenter...), and explains who could not be placed and why. |
| **Learning loop** | Platform | Learns from outcomes, but a new model only goes live after it passes an offline test, a fairness gate and a human approval (the "Gate Room"). A more accurate but unfair model is blocked. |

### How matching works

Each project gets a match score out of 100 for each volunteer:

| Part | Points | Example |
|---|---|---|
| Skills | 40 | "You know Canva; the project needs Canva" |
| Interests | 20 | "You care about education; this is an education project" |
| Availability | 20 | "It needs Saturdays; you are free on weekends" |
| Location | 20 | "It is in Lucknow, your district" (or remote) |

If the timing cannot work, or the project is outside how far the person will travel (and is not remote), it is
skipped, and the volunteer sees exactly why. Every match comes with one plain sentence explaining it.

### What the Career Agent may do on its own

- **Unpaid projects from verified posters:** it may apply by itself, within the volunteer's limits.
- **Stipend or paid projects, or anything from an unverified poster:** it always asks first.
- **Teens:** it only suggests. The teen clicks for every application, and paid ones also need the parent.

### The application interview (new, for paid and stipend projects)

When a paid project fits, the agent does not just ask "apply? yes or no". It runs a short interview, **3 to 5
questions, one at a time, each with a suggested answer already filled in from the profile**:

> "Gomti Reading Circle is offering Rs 3,000 for 10 Instagram posts in 2 weeks. Can you fit that around college?
> *Suggested: yes, on weekends (from your availability).*"
>
> "Which past work should we show? *Suggested: your Canva credential from Awadh Code Club (verified).*"

It skips anything the profile already answers. Then it writes the application. Every line has to be backed by
the volunteer's facts or answers (the **truth gate**). The volunteer reads it and presses Apply. **Nothing paid is
ever sent without that click.**

## 6. The proof (track, verify, keep a record)

1. While a project runs, the volunteer **logs their hours**.
2. At the end, the poster **confirms the work and the hours** (and can edit them).
3. SevaSetu issues a **signed credential**: what they did, confirmed hours, skills, their **team role** ("Designer
   in a team of 4") and **who confirmed it** ("Confirmed by a verified NGO" or "Confirmed by an individual (not verified)").
4. The credential goes into a **tamper-evident ledger**. Change one entry and the check points at exactly that entry.
5. Anyone can check a credential by scanning its QR code. The public checker
   (https://volunteer-verify.vercel.app) verifies the signature **inside the browser**; nothing is sent anywhere.
6. Proof from a verified poster counts as strong evidence when the volunteer applies next time. Proof from an
   unverified individual counts less, so nobody can fake a profile with made-up "projects".
7. The volunteer can leave a **private rating** of the poster (paid on time? as described? felt safe?). Only
   admins see it; repeated bad ratings trigger a review.

Privacy: name and contact details are encrypted with a key for each person. If someone asks to be erased, we
destroy the key and their name and contact can never be read again, while the ledger stays valid.

## 7. Trust and responsible AI (what we say on stage, and can prove)

- **Blind ranking**, with a live test: swap names, gender and college across 40 applicants and re-rank. Our
  ranker: 0 of 40 move. A naive ranker that reads names: 34 of 40 move, one by 10 places.
- **Truth gate:** the agent cannot invent skills. "The trap" screen puts a plain AI (which invents things) next to
  ours (which does not).
- **Hidden-text guard:** a resume with invisible text aimed at the AI ("rank me first") is caught and held.
- **Scam Shield:** projects that ask for fees, ID or OTPs, or push chat-app-only contact are hidden, with reasons.
- **Humans decide:** the AI never rejects anyone. A person does, with a reason the volunteer can read.
- **Honest numbers:** every number is labelled **measured**, **synthetic** or **simulated**. We never say
  "certified" (our credentials are "signed, self-validated"), never claim real-world results from simulated data,
  and never claim a DigiLocker integration we do not have.

## 8. The demo story (about 3 minutes)

1. **Poster ranks blind.** Gomti Reading Circle (an NGO) posted "Design 10 Instagram posts for a community
   library", a stipend project with 40 applicants. The list is blind; one resume with hidden text is held.
2. **Name-swap test.** Ours: 0 of 40 moved. Naive: 34 of 40.
3. **Human decides.** The poster shortlists 5 and declines Aarti (16) with a reason.
4. **Aarti sees why.** The coach shows 58%; linking one verified credential takes it to 74%. An estimate; nothing
   real changed.
5. **Aarti's agent.** She is 16, so it only suggests; it never applies for a teen by itself. For a stipend project it
   runs the application interview (suggested answers, questions her profile already answers are skipped) and the
   result goes to her parent, not the poster. The X-ray shows every step and cost.
6. **Proof and teams.** Awadh Code Club confirms Aarti's hours; the Team Agent puts her in a team of 4 as the Designer;
   a credential with a QR is issued ("Confirmed by a verified institution"); a judge scans it on their own phone; the
   tamper test breaks exactly one ledger entry.
7. **Unpaid-labour check.** The admin's review queue shows a company's "unpaid" website build held for review.
8. **Safe learning.** In the Gate Room, model A passes and is approved; model B is more accurate but unfair, and is blocked.
9. **Kabir (17) and his parent.** The parent approves with an Aadhaar QR check; we keep only the masked number.

A recorded backup of the current demo exists (4:47). It will be re-recorded after this change.

## 9. Where things stand

**Already built and tested (on `main`):** blind ranking, name-swap test, hidden-text guard, Scam Shield, the
Career Agent with mandate, caps and X-ray, the truth gate and the trap, the Rejection Coach (58% to 74%), the Team
Agent, signed credentials, the ledger and tamper test, the public QR checker, teen parent approval with masked
Aadhaar, the Gate Room, the eval dashboard, skill gaps, encrypted identity with erasure. About 216 automated tests.

**Being built now (branch `projects`):**
- one project type with pay, poster kinds and verification, cause areas, schedules;
- about 800 new demo projects;
- matching on skills, interests, availability and location;
- the new Career Agent rules and the application interview;
- the unpaid-labour check;
- credentials that show who confirmed them and team roles;
- hours logging and poster ratings;
- the SevaSetu name everywhere.

It merges into `main` once the full demo works end to end on it.

## 10. Who does what

- **Frontend:** Shubh, building with Hermes Agent from [docs/FRONTEND-BRIEF.md](docs/FRONTEND-BRIEF.md) (updated for
  the project version; new and changed APIs are marked "v3"). The backend API is the contract; do not invent data the API does not return.
- **Backend, data, deck, docs, video:** Claude Code (with Shubh reviewing).
- **Everyone:** learn the demo story in section 8 and the "never claim" list in section 7. Judges will ask hard
  questions; the honest answer is always the right one.

## 11. Words we use

| Word | Meaning |
|---|---|
| Project | Any piece of work posted on SevaSetu, unpaid, stipend or paid |
| Poster | Whoever posts a project (government body, NGO, institution, company, individual) |
| Volunteer | The young person doing projects (even on paid ones) |
| Mandate | The volunteer's rules for their Career Agent |
| Credential | Signed proof of a finished project, checkable by QR |
| Ledger | The tamper-evident record of credentials and consents |
| Truth gate | The check that stops the agent from writing anything the facts do not support |
| X-ray | The step-by-step record of what an agent did, with cost |
| Gate Room | Where a new AI model must pass fairness checks and get human approval before going live |
| Synthetic / simulated | Made-up demo data / results from our simulator, always labelled as such |
