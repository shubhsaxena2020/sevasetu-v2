# SevaSetu: concept v3 (projects), decided 8 Dec 2026

Problem statement: AI Kaushal 2026, UC16 "AI Youth Volunteer and Community Project Matcher" (mentor
refinement: youth volunteer and community **project** platform). Same agents, same architecture, same trust
layer as before; the scope changes from "jobs + internships + freelance + volunteering" to **projects**.

No government branding. SevaSetu is an independent site where government bodies, NGOs, institutions, private
companies and individuals all post projects.

## 1. One listing type: the project

A bounded piece of work with a start and an end. No jobs, no internships, no hackathons/competitions/learning
listings (learning survives only as "learn this skill" links in Skill gaps).

Every project has:
- **pay**: `unpaid` (volunteer), `stipend` (honorarium), or `paid` (fixed amount for the project). Amount is
  stated up front for stipend/paid. A project that asks applicants for a fee is blocked (Scam Shield).
- **poster kind**: `government`, `ngo`, `institution`, `company`, `individual`.
- **cause area**: education, environment, health, animal_welfare, disaster_relief, digital_inclusion,
  community, arts_culture, sports.
- **mode**: onsite, remote, hybrid; district/state for onsite and hybrid.
- **schedule**: start, end, hours per week, days (`weekdays`, `weekends`, `any`).
- **team**: size min..max and roles (e.g. designer, writer, presenter); skills needed.

## 2. Who can take projects

Anyone 15+, designed for 15-29. Teens (15-17): parent approval before applying (existing consent flow), no
hazardous projects, and for stipend/paid projects the parent approves that specific project and payment goes
to the parent's account. 18+: no extra rules.

## 3. Trusting posters

| Poster | Verified by | Badge |
|---|---|---|
| government | official email domain (.gov.in / .nic.in) | Verified government body |
| ngo | NGO Darpan ID (mock check in the demo, labelled) | Verified NGO |
| institution | .ac.in / .edu.in domain | Verified institution |
| company | company domain (+ optional CIN) | Verified company |
| individual | phone + email only | Individual (not verified) |

- Unverified posters (all individuals, and any unverified org) cannot recruit under-18s: teens never see them.
- "Unpaid" projects from companies that look like regular commercial work are flagged
  `possible_unpaid_labour` and held for admin review.
- Scam Shield stays on for everyone.

## 4. Matching (UC16: skills, interests, location, availability)

Volunteer profile: skills (facts), **interests** (cause areas), **availability** (hours/week, days, optional
dates), home district/state, **travel radius** (`district`, `state`, `remote_only`).

Match score 0-100 = skills 40 + interests 20 + availability 20 + location 20. Schedule overlap and travel radius
are also hard rules: no overlap, or outside the radius and not remote, means skip with that reason. Every match
carries one plain-English line ("Matches your Canva skill and your interest in education; Saturdays fit your
weekends; in Lucknow, your district."). Mandate gains a pay preference: `unpaid_only`, `stipend_ok`,
`paid_only`, `any`.

## 5. Career Agent rules

- Unpaid projects from verified posters: may auto-apply within caps (daily, weekly, one per poster).
- Stipend/paid projects, and anything from an unverified poster: always "needs your approval".
- Teens: suggest only; every application needs the teen's click; paid ones also need the parent's approval of
  that project.
- **Application interview** for stipend/paid projects: 3-5 questions, one at a time, each with a recommended
  answer pre-filled from the profile; questions already answered by the profile are skipped. Answers become
  facts with the right strength (self-claim unless linked to a credential). The agent drafts a truth-gated
  note; the volunteer presses Apply (teens: goes to the parent instead). Nothing is sent without the click.
- Every action and skip stays in the X-ray.

## 6. Proof

- Any poster can confirm completion and hours. The credential states who confirmed it and their verification
  level ("Confirmed by a verified NGO" vs "Confirmed by an individual (not verified)").
- Rankers weight that: a credential from a verified poster is strong evidence; from an unverified poster it
  counts like a document.
- Hours: the volunteer logs hours during the project; the poster confirms or edits them at the end; only
  confirmed hours go into the credential.
- The volunteer can leave a private rating of the poster (paid on time, as described, felt safe); admins see
  it; repeated bad ratings trigger review. No public reviews.

## 7. Teams

A project may ask for a team of N with roles. After the poster accepts volunteers, the Team Agent forms teams
from the accepted people covering roles, balancing skills, keeping a shared language, never placing an
under-18 alone with unverified adults. No group applications. Each member's credential names their role.

## 8. Data

Every project is posted on SevaSetu (no external/licensed listing lane in the product). About 800 synthetic
projects across poster kinds and cause areas, ~70% unpaid / 20% stipend / 10% paid, Uttar Pradesh districts,
Lucknow heaviest, all labelled synthetic. Real public datasets stay only for evaluation (e.g. the guard on
4,226 real listings). Demo personas and story beats stay: Gomti Reading Circle's "Design 10 Instagram posts for
a community library" becomes a stipend project by an NGO with the same 40 applicants (58% -> 74%, name-swap
0 of 40 vs 34 of 40 hold); Awadh Code Club is an institution-style organiser; Aarti and Kabir unchanged.
