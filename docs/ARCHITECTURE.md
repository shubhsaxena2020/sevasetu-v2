# Architecture

This describes what is in the repository today. Where the schema or compose file holds something the code
does not use yet, that is said explicitly.

## 1. Request path

One FastAPI process, one Postgres database, and an optional OpenAI-compatible LLM endpoint. There is no
queue, worker or cache service in the running code.

```mermaid
flowchart LR
    subgraph Browser
        FE["Frontend<br/>Vite + React (port 5173)"]
        VW["Public verifier<br/>verify-web (static page)"]
    end

    subgraph API["FastAPI (port 8010)"]
        AUTH["Bearer token auth<br/>roles: person, poster, organiser, admin"]
        ROUTES["Routes<br/>opportunities, profiles, applications, postings,<br/>consent, proof, tailor, tools, gate, evals, analytics"]
        AG["Agents<br/>career, coach, tailor, resume_parse"]
        EN["Engines (plain code)<br/>policy, ranker, truth_gate, guard, scam,<br/>dedup, teams, fairness, skillgap, ledger"]
        LLMC["llm.py<br/>record / replay, schema check, budget"]
    end

    subgraph PG["Postgres 16 + pgvector"]
        T["Tables: people, facts, mandates, applications,<br/>rubrics, rank results, consents, credentials"]
        EV["events (append-only)"]
        LG["ledger_entries (append-only hash chain)"]
    end

    GW["LLM gateway<br/>any OpenAI-compatible endpoint"]
    CACHE["llm_cache/ (recorded responses)"]
    CLI["verify-cli<br/>sevasetu-verify (Rust)"]

    FE -->|"/api proxy"| AUTH --> ROUTES
    ROUTES --> AG
    ROUTES --> EN
    AG --> EN
    AG --> LLMC
    ROUTES --> LLMC
    LLMC -->|"live or record mode"| GW
    LLMC <--> CACHE
    ROUTES --> T
    ROUTES --> EV
    ROUTES --> LG
    FE -.->|"QR link, credential in URL fragment"| VW
    CLI -.->|"same test vectors as Python engine"| EN
```

Notes:

- **Frontend to API.** The Vite dev server proxies `/api` to `http://127.0.0.1:8010` (`frontend/vite.config.ts`).
  CORS only allows local dev origins on ports 51xx.
- **Auth.** Tokens are `base64url(JSON claims) + HMAC-SHA256` (`api/auth.py`). Roles gate routes through
  `need(caller, ...)`. `SEVASETU_SECRET` signs tokens; without it a random per-process secret is used.
  `POST /auth/demo-token` exists only while `SEVASETU_DEMO_AUTH` is not `0`.
- **Engines versus agents.** Engines are deterministic modules with no I/O. Agents orchestrate engines, the
  database and, where used, the LLM. The LLM can only fill fields that plain code then checks, and every LLM
  step has a deterministic fallback (`engines/llm_evidence.py`, `agents/tailor.py`, `agents/resume_parse.py`).
  The Career Agent's policy engine and the ranker's score contain no model call.
- **LLM client.** `LLM_MODE` is `auto`, `live`, `record` or `replay`. Replay answers only from `llm_cache/`;
  a request that was never recorded raises `ReplayMiss` and the caller falls back. The repository ships no
  recordings, so the default demo setup uses the fallbacks. Every call is checked against a per-run budget
  of calls, tokens and estimated rupees. Untrusted text is passed through the ingest guard and fenced.
- **Search.** `GET /opportunities` uses Postgres full-text search (`tsvector`, `websearch_to_tsquery`) and
  collapses duplicates to one card per dedup cluster. The `embedding` and `prefs_vector` columns exist
  (pgvector) but no similarity query uses them yet.
- **Not wired.** The compose file starts Jaeger, but the backend has no OpenTelemetry instrumentation; the
  X-ray view is built from the `agent_steps` table. A `jobs` table and a `merkle_roots` table exist in the
  schema; the code does not use them (the Merkle root is computed on request).
- **Time.** `clock.py` reads `SEVASETU_NOW`, which pins the seeded demo world to 2026-12-09 10:00 IST.

## 2. Application state machine

From `backend/src/sevasetu/domain/application.py`. Every move goes through one `transition()` function that
checks both the move and the actor, and writes an event. The Career Agent can queue, skip, submit or ask for
approval, but it has no transition into `declined`; the Ranking Agent has no transitions at all (it writes
recommendations, a human clicks). A database CHECK repeats the rule: no `declined` transition by any actor
other than `poster`.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> queued: career_agent
    draft --> submitted: applicant
    queued --> needs_approval: career_agent
    queued --> submitted: career_agent
    queued --> skipped: career_agent (reason)
    needs_approval --> submitted: applicant
    needs_approval --> skipped: applicant (reason)

    submitted --> viewed: poster
    viewed --> shortlisted: poster
    viewed --> held: poster
    viewed --> declined: poster only (reason)
    held --> shortlisted: poster
    held --> declined: poster only (reason)
    shortlisted --> advanced: poster
    shortlisted --> declined: poster only (reason)
    advanced --> offered: poster
    advanced --> declined: poster only (reason)
    offered --> accepted: applicant
    offered --> rejected_offer: applicant

    submitted --> closed: system
    viewed --> closed: system
    held --> closed: system

    submitted --> withdrawn: applicant
    viewed --> withdrawn: applicant
    held --> withdrawn: applicant
    shortlisted --> withdrawn: applicant
    advanced --> withdrawn: applicant

    declined --> [*]: coach available
    closed --> [*]: coach available
    skipped --> [*]
    accepted --> [*]
    rejected_offer --> [*]
    withdrawn --> [*]
```

- Moving to `declined` or `skipped` requires a reason string; an empty reason raises `IllegalTransition`,
  which the API returns as HTTP 409.
- The Rejection Coach is available when an application is `declined` or `closed`.
- The idempotency key is a hash of person, opportunity and mandate version, so a repeated click yields one
  application.
- The poster console shows only an alias (`C-XXXXX`) per applicant. Names, gender, college and city are not
  inputs to the ranker.

## 3. Data-protection design

What the schema and code do today, and what is still design.

```mermaid
flowchart TB
    subgraph Rankers["Never reads identity"]
        R["Ranker, coach, policy, fit"]
    end
    subgraph Profile["Profile tables"]
        P["people (dob, district)"]
        F["facts (kind, source, evidence)"]
    end
    subgraph Vault["Identity tables (schema only)"]
        K["person_keys (per-person wrapped key,<br/>shredded_at)"]
        IV["identity_vault (nonce + ciphertext:<br/>name, email, phone, photo, college)"]
    end
    subgraph Chain["Ledger"]
        L["ledger_entries<br/>commitments only (SHA-256)"]
    end
    EVT["events (minor = true for under-18s)"]
    TRAIN["Learning loader<br/>(load_training)"]

    R --> P
    R --> F
    K -. "deleting the key would make<br/>the vault row unreadable" .-> IV
    R -. "no access" .-> IV
    F -->|"consent commitment uses a<br/>per-record salt kept with the PII"| L
    EVT -->|"under-18 rows dropped"| TRAIN
```

- **Identity separate from rankers.** The ranker's only input is the evidence list built from facts. Name,
  gender, college and city are stripped before ranking, and the name-swap probe checks that rotating them
  leaves the ranker's input byte-identical. The schema puts name, email, phone, photo and college in an
  encrypted `identity_vault` keyed per person.
- **Minors' events excluded from training.** `log_event` marks every event about an under-18 with
  `minor = true`. `sim/world.training_sessions` and `learning/data.load_training` drop under-18 sessions
  before any model is trained (DPDP Act s.9(3)). This is enforced in the simulator-backed loop; there is no
  production training pipeline.
- **Crypto-shredding (built for identity).** The ledger stores only commitments. The consent commitment is
  `sha256(salt || canonical(payload))` with the salt stored beside the personal data, so deleting that data
  makes the commitment unlinkable without breaking the chain. Name, email, phone and college live in
  `identity_vault`, encrypted (AES-GCM) with a per-person data key that is itself wrapped by a master key
  derived from `SEVASETU_SECRET` (`engines/vault.py`). `POST /me/erase` destroys the wrapped key
  (`person_keys.wrapped_key = NULL`, `shredded_at` set), so the ciphertext left behind is unreadable for good;
  a test checks this and that the ledger still verifies. Not covered by the key: facts, applications and
  credential claims (stored in clear in `credentials`; the credential ledger commitment is an unsalted hash of
  the credential id and claims hash).
- **Aadhaar.** Verification returns only the masked number (`XXXX-XXXX-1234`), date of birth, signature
  result, a `test_data` flag and a hash of the payload. The full 12 digits exist only in the QR the person
  scans. In this repository the signing key is our own test key (`engines/aadhaar.py`).
- **Parent consent.** The one-time link is stored only as a hash and expires after 72 hours. The consent
  record keeps parent email, IP, user agent, consent text version and hash. Withdrawal uses the same link
  and appends a second ledger entry.
- **Append-only tables.** Postgres triggers (`forbid_change`) refuse UPDATE and DELETE on `events` and
  `ledger_entries`.

## 4. Credential verification path

```mermaid
sequenceDiagram
    autonumber
    participant Org as Organiser (browser)
    participant API as FastAPI /credentials
    participant DB as Postgres
    participant Phone as Judge's phone
    participant Web as verify-web (static page)
    participant CLI as sevasetu-verify (Rust)

    Org->>API: confirm contribution (achievement, hours, skills)
    API->>API: claimsHash = SHA-256(canonical(claims))
    API->>API: sign canonical(document without proof) with issuer Ed25519 key
    API->>DB: append ledger entry (SHA-256 of credential id + claims hash)
    API->>DB: store credential, add a verified fact for the person
    API-->>Org: credential id, ledger seq, issuer key, public_verify_url
    Note over Org,Phone: URL = verifier base + "#c=" + base64url(signed JSON)
    Phone->>Web: open URL (the fragment is not sent to any server)
    Web->>Web: parse JSON keeping number text, rebuild canonical JSON
    Web->>Web: check claimsHash, then Ed25519 signature against a published issuer key
    Web-->>Phone: verified / tampered / unknown issuer
    CLI->>CLI: same checks offline: sevasetu-verify credential.json --key issuer_key
```

- **Issuer key.** Ed25519. `SEVASETU_ISSUER_SEED` (64 hex characters) selects the production key; without it
  the code uses a fixed development key and reports `production_key: false`. The issuer id
  `did:web:sevasetu.example` is a placeholder.
- **Canonical JSON.** UTF-8, keys sorted, separators `,` and `:`, no ASCII escaping, Python float formatting.
  The signature covers the document without its `proof` member; `proofValue` is base64url without padding.
  The format is shaped like W3C VC 2.0 / Open Badges 3.0 and labelled self-validated.
- **Three implementations, one set of vectors.** Python (`engines/ledger.py`), Rust (`verify-cli/`) and
  JavaScript (`verify-web/verify.js`, using a vendored noble-ed25519) run the same vectors generated by
  `backend/scripts/make_verify_vectors.py`, including a one-character tamper, a Unicode tamper, and a tamper
  where `claimsHash` was recomputed so only the signature catches it.
- **Browser page.** The verifier page ships a fixed list of issuer public keys, carries the credential in the
  URL fragment, and sets a CSP of `connect-src 'none'`, so it makes no network request after loading.
- **Server-side chain check.** `GET /ledger/verify` re-hashes the whole chain
  (`entry_hash = SHA-256(prev_hash|seq|kind|commitment|ts)`), returns the first bad sequence number and a
  Merkle root. `?tamper_seq=N` edits that entry in memory (the database refuses the edit) so the UI can
  turn exactly that entry red. Neither the browser verifier nor the Rust CLI checks the chain yet.
