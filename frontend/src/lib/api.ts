// Typed API client. Types are hand-written from the live responses (the OpenAPI schema leaves
// most response bodies untyped). Shared by every page; the seeker, poster and ops pages all use it.

export const BASE: string = import.meta.env.VITE_API_URL ?? "/api";

let token: string | null = null;
export const setToken = (t: string | null) => {
  token = t;
};

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : ((detail as { message?: string; error?: string })?.message ?? (detail as { error?: string })?.error ?? `HTTP ${status}`));
    this.status = status;
    this.detail = detail;
  }
  /** machine code such as "coach_after_outcome", when the API sent one */
  get code(): string | undefined {
    const d = this.detail as { error?: string } | string;
    return typeof d === "object" && d ? d.error : undefined;
  }
}

export async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method,
    headers: {
      ...(body !== undefined ? { "content-type": "application/json" } : {}),
      ...(token ? { authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  const data = text ? safeJson(text) : null;
  if (!res.ok) throw new ApiError(res.status, (data as { detail?: unknown } | null)?.detail ?? data ?? res.statusText);
  return data as T;
}
const safeJson = (t: string) => {
  try {
    return JSON.parse(t);
  } catch {
    return t;
  }
};

/* ---------- types ---------- */

export type OppType = "volunteering" | "hackathon" | "competition" | "learning" | "freelance" | "internship" | "job";
export const OPP_TYPES: OppType[] = ["volunteering", "hackathon", "competition", "learning", "freelance", "internship", "job"];
export type Lane = "native" | "licensed" | "community";
export type Role = "person" | "poster" | "organiser" | "admin";

export interface Comp {
  kind: string;
  min: number | null;
  max: number | null;
  period: string | null;
  currency: string;
}
export interface Opportunity {
  id: string;
  type: OppType;
  lane: Lane;
  title: string;
  org: { id: string; name: string; verified: boolean; trust_tier: number };
  description: string;
  skills: string[];
  location: { city: string | null; district: string | null; state: string | null; remote: boolean };
  comp: Comp | null;
  min_age: number;
  hazardous: boolean;
  posted_at: string | null;
  valid_through: string | null;
  apply: { url: string | null; mode: "native" | "external"; form_schema: unknown };
  team: { min: number; max: number; roles?: string[] } | null;
  trust: { score: number; reasons: string[] };
  source: { id: string; attribution: string | null; terms_url: string | null };
  copies: number;
  eligibility?: { ok: boolean; reason: string };
  also_listed_at?: { id: string; source: string; url: string | null }[];
  has_rubric?: boolean;
}
export interface SearchResult {
  total: number;
  limit: number;
  offset: number;
  items: Opportunity[];
}

export type FactSource = "verified_credential" | "document" | "self_claim";
export interface Fact {
  id: string;
  kind: string;
  value: string;
  source: FactSource;
  evidence_ref: string | null;
  confidence: number;
}
export interface Mandate {
  person_id?: string;
  types: OppType[];
  min_fit: number;
  cap_daily: number;
  cap_weekly: number;
  cap_per_org: number;
  comp_floor: number | null;
  locations: string[];
  excluded_orgs: string[];
  approval_above: number | null;
  expires_at: string;
  version?: number;
}
export interface Me {
  id: string;
  age: number;
  tier: string;
  district: string | null;
  consent: { id: string; status: string } | null;
  can_apply: boolean;
  facts: Fact[];
  credentials: string[];
  mandate: Mandate | null;
}

export interface Pick {
  opportunity_id: string;
  title: string;
  reason: string;
  ev: number;
  fit: number;
  propensity: number | null;
  apply_url: string | null;
}
export interface Digest {
  run_id: string;
  policy_version: string;
  mandate_version: number;
  applied: Pick[];
  needs_approval: Pick[];
  skipped: Pick[];
  ready_pack: Pick[];
  applications: { application_id: string; opportunity_id: string; state: string }[];
  estimates_note: string;
}
export interface AgentStep {
  seq: number;
  kind: "plan" | "tool" | "policy" | "output" | string;
  name: string;
  detail: Record<string, unknown>;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number | null;
  cost_inr: number | null;
}
export interface AgentRun {
  run_id: string;
  started_at: string;
  finished_at: string | null;
  digest: Digest;
  steps: AgentStep[];
}

export interface ApplicationRow {
  id: string;
  opportunity_id: string;
  title: string | null;
  state: string;
  mode: string;
  mandate_version: number | null;
  created_at: string;
  updated_at: string;
  coach_available: boolean;
}

export interface Evidence {
  criterion_id: string;
  met: "yes" | "partial" | "no";
  quote: string | null;
  source: string | null;
  confidence: number;
}
export interface Estimate {
  score: number;
  qualifying_pct: number;
  ci: [number, number];
  gaps: string[];
  evidence: Evidence[];
}
export interface WinningProfile {
  mode: "aggregate" | "synthetic";
  k: number;
  k_min: number;
  note?: string;
  cells: { criterion_id: string; text: string; share_with_evidence?: number; typical?: string }[];
}
export interface Recourse {
  action: "link_fact";
  fact_id: string;
  fact: string;
  source: FactSource;
  cost: string;
  qualifying_pct_after: number;
  lift: number;
  ci_after: [number, number];
}
export interface CoachReport {
  available: boolean;
  reason?: string;
  rubric_version?: number;
  current: Estimate;
  ranked: { rank: number; n: number; recommendation: string; qualifying_pct: number } | null;
  not_scored: string[];
  winning_profile: WinningProfile;
  recourse: Recourse[];
  advice: string[];
  note: string;
}
export interface Simulation {
  before: Estimate;
  after: Estimate;
  lift: number;
}

export interface Credential {
  id: string;
  type: string[];
  issuer: { id: string };
  validFrom: string;
  claimsHash: string;
  proof: { type: string; cryptosuite: string; verificationMethod: string; proofValue: string };
  credentialSubject: { id: string; claims: { hours?: number; skills?: string[]; achievement: string; organiser_org?: string } };
}
export interface Verification {
  valid_signature: boolean;
  issuer: string;
  known_to_us: boolean;
  revoked: boolean;
  in_ledger_seq: number | null;
  assurance: string;
  issuer_key_kind: string;
}

export interface SearchParams {
  q?: string;
  type?: OppType[];
  remote?: boolean;
  show_hidden?: boolean;
  limit?: number;
  offset?: number;
}

/* ---------- endpoints ---------- */

export const api = {
  demoToken: (sub: string, role: Role, org_id?: string | null) =>
    req<{ token: string; role: Role }>("POST", "/auth/demo-token", { sub, role, org_id: org_id ?? null }),
  me: () => req<Me>("GET", "/me"),
  search: (p: SearchParams = {}) => {
    const qs = new URLSearchParams();
    if (p.q) qs.set("q", p.q);
    p.type?.forEach((t) => qs.append("type", t));
    if (p.remote !== undefined) qs.set("remote", String(p.remote));
    if (p.show_hidden) qs.set("show_hidden", "true");
    qs.set("limit", String(p.limit ?? 24));
    if (p.offset) qs.set("offset", String(p.offset));
    return req<SearchResult>("GET", `/opportunities?${qs}`);
  },
  opportunity: (id: string) => req<Opportunity>("GET", `/opportunities/${encodeURIComponent(id)}`),
  addFact: (kind: string, value: string) => req<{ id: string; kind: string; value: string; source: FactSource }>("POST", "/me/facts", { kind, value }),
  putMandate: (m: Omit<Mandate, "person_id" | "version">) => req<Mandate>("PUT", "/me/mandate", m),
  runAgent: () => req<Digest>("POST", "/agent/run"),
  agentRun: (id: string) => req<AgentRun>("GET", `/agent/runs/${encodeURIComponent(id)}`),
  applications: () => req<ApplicationRow[]>("GET", "/applications"),
  apply: (opportunity_id: string) => req<ApplicationRow>("POST", "/applications", { opportunity_id }),
  moveApplication: (id: string, to: string, reason?: string) =>
    req<ApplicationRow>("POST", `/applications/${encodeURIComponent(id)}/move`, { to, reason }),
  coach: (appId: string) => req<CoachReport>("GET", `/applications/${encodeURIComponent(appId)}/coach`),
  simulate: (appId: string, add_fact_ids: string[]) =>
    req<Simulation>("POST", `/applications/${encodeURIComponent(appId)}/coach/simulate`, { add_fact_ids }),
  credential: (id: string) => req<Credential>("GET", `/credentials/${encodeURIComponent(id)}`),
  verifyCredential: (id: string) => req<Verification>("GET", `/verify/credential/${encodeURIComponent(id)}`),
};
