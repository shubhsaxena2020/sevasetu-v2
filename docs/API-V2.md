# API v2: volunteer projects, chat and contact sharing

All routes need `Authorization: Bearer <token>`. Errors use `{"detail": {"error": "<code>", "message": "..."}}` unless noted.
Roles: `person` (volunteer), `poster` / `organiser` (organisation side, token carries `org_id`), `admin`.
The organisation side never sees a volunteer's name: candidates are shown by alias (`C-XXXXX`).

## Organisation side (backend/src/sevasetu/api/routes/projects.py)

### POST /projects  (poster, organiser)
Creates a volunteer project. The application window runs `posted_at .. closes_at` (default 24 h, `window_hours` 1..720).
Text that looks like a scam or aims instructions at AI agents is refused with 422 `posting_rejected`.
A rubric v1 is built from `requirements` (must-have skills count double; weight grows with level).
```json
{"title": "Teach Scratch to village kids", "description_md": "Weekend sessions.",
 "requirements": {"skills": [{"name": "Scratch", "level": 2, "must": true}, {"name": "Hindi", "level": 2}],
                  "min_hours": 0, "languages": [], "keywords": []},
 "slots": 3, "city": "Lucknow", "district": "Lucknow", "state": "Uttar Pradesh", "remote": false,
 "schedule": {"hours_per_week": 6}, "min_age": 15, "hazardous": false, "window_hours": 24}
```
201 returns the project view (below).

### Project view (GET /projects/mine, GET /projects/{id}, POST /projects)
```json
{"id": "proj-1a2b3c4d5e", "title": "...", "description_md": "...", "org_id": "org-x",
 "window_status": "open", "posted_at": "2026-12-09T04:30:00Z", "closes_at": "2026-12-10T04:30:00Z",
 "seconds_left": 86400, "slots": 3, "hired": 0, "offered": 0,
 "applicants": {"submitted": 4, "skipped": 1}, "requirements": {}, "city": "Lucknow", "district": null,
 "state": "Uttar Pradesh", "remote": false, "schedule": {}, "min_age": 15, "hazardous": false,
 "trust": {"score": 1.0, "reasons": []}}
```
`window_status`: `open` -> `closed` -> `ranked` -> `filled`. `GET /projects/mine` (a list) and `GET /projects/{id}`
close any project whose window has run out first (unsent drafts skipped, screening run).

### GET /projects/{id}/candidates
Everyone still in the running, by alias. `rank` is null until ranking has run.
```json
{"opportunity_id": "proj-1", "window_status": "ranked",
 "candidates": [{"alias": "C-0963C", "state": "submitted", "rank": null, "chat_open": false}]}
```

### POST /projects/{id}/close
Close early. Unsent drafts are skipped and screening runs. 409 `not_open` if already closed.
```json
{"opportunity_id": "proj-1", "status": "ranked", "skipped": 1, "ranked": 0}
```

### POST /projects/{id}/candidates/{alias}/hire
Moves the candidate to `offered` and posts the system message "You have been offered a place on <title>".
409 `window_open` while applications are still open; 409 `project_filled` after fill.
```json
{"alias": "C-0963C", "state": "offered"}
```
When the volunteer accepts (`POST /applications/{id}/move {"to": "accepted"}`) and accepted count reaches `slots`, the
project becomes `filled`: everyone not hired moves to `closed` and their coach opens (`coach_available: true`).
Accepting after the project is full returns 409 `project_filled`.

### POST /projects/{id}/fill
Stop hiring now (closes the window first if still open). 409 `project_filled` if already filled.
```json
{"opportunity_id": "proj-1", "status": "filled", "closed": 12}
```

### GET /org/me, PATCH /org/me  (poster, organiser)
```json
{"kind": "educational", "city": "Kanpur", "state": "Uttar Pradesh"}
```
returns `{"id", "name", "kind", "city", "state", "verified", "verified_by"}`. `kind` is one of government, psu,
educational, ngo, csr, private. `verified` cannot be set here.

### POST /admin/orgs/{org_id}/verify  (admin)
```json
{"verified_by": "NGO Darpan"}
```
Sets `verified: true`, `verified_by`, trust tier at least 2. Returns the org view.

## Chat (backend/src/sevasetu/api/routes/chat.py)

A thread exists per application once its state is `shortlisted`, `advanced`, `offered` or `accepted`.
Before that, thread routes return 409 `{"error": "chat_not_open"}`. Anyone who is not a party gets 403.

### GET /threads
Volunteer: their threads (`with` = organisation name). Organisation: its threads (`with` = alias, never the name).
```json
[{"application_id": "app-1", "project_id": "proj-1", "title": "Teach Scratch", "state": "shortlisted",
  "with": "C-0963C", "unread": 1, "contact_shared": false,
  "last_message": {"id": "msg-1", "sender": "applicant", "mine": false, "body": "...", "flags": [],
                   "created_at": "2026-12-09T05:00:00Z", "read_at": null}}]
```

### GET /threads/{application_id}/messages
Marks the other side's messages read. `sender` is `applicant`, `poster` or `system`; `mine` is relative to the caller.
```json
{"application_id": "app-1", "title": "Teach Scratch", "state": "shortlisted", "contact_shared": false,
 "with": "C-0963C", "messages": [{"id": "msg-1", "sender": "applicant", "mine": false,
 "body": "Call me on [contact hidden until shared]", "flags": ["contact_masked"], "created_at": "...", "read_at": "..."}]}
```

### POST /threads/{application_id}/messages  (201)
```json
{"body": "Call me on +91 98765 43210"}
```
Body max 2000 chars. Phone numbers (10-digit, `+91`, spaced or dashed), emails and UPI ids become
`[contact hidden until shared]` and the message gets flag `contact_masked`, unless a contact request for this
application is currently approved. Prompt-injection and scam patterns are stored with the message as flags
(for example `injection_phrase`, `asks_for_fee`); the message is not dropped. After a revoke, old messages are masked again.

## Contact sharing

### PUT /me/contact  (person)
The volunteer's own details, stored encrypted in the identity vault; returns `{"on_file": ["email", "phone"]}`.
```json
{"phone": "9876543210", "email": "me@example.com", "whatsapp": null, "name": null}
```

### POST /threads/{application_id}/contact-request  (organisation, 201)
```json
{"fields": ["phone", "email"], "note": "To share the venue"}
```
`fields` is a subset of `phone`, `email`, `whatsapp`. 409 `request_pending` if one is already pending.
```json
{"id": "cr-1", "application_id": "app-1", "fields": ["email", "phone"], "note": "To share the venue",
 "status": "pending", "created_at": "...", "decided_at": null}
```

### GET /me/contact-requests  (person)
Same objects plus `project_id`, `title`, `org`. Status: `pending`, `approved`, `declined`, `revoked`.

### POST /contact-requests/{id}/decide  (the volunteer who owns the application)
```json
{"approve": true}
```
403 for anyone else. For an under-18 an approval also needs an approved, active parental consent, otherwise
403 `{"error": "parent_consent_needed"}`. Approval writes a `consent` ledger entry (commitment only; returned as
`ledger_seq`) and posts a system message. 409 `already_decided` if not pending.

### POST /contact-requests/{id}/revoke  (the volunteer)
Approved -> `revoked`, with a new ledger entry. The organisation loses access at once.

### GET /threads/{application_id}/contact  (organisation)
Only while a request is approved; otherwise 403 `{"error": "contact_not_shared"}` (also for the volunteer).
Fields not on file come back as `null`.
```json
{"request_id": "cr-1", "approved_at": "2026-12-09T06:00:00Z", "fields": {"email": "me@example.com", "phone": "9876543210"}}
```
