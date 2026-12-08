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

// Set by the session: fetches a fresh demo token. Used once when the API rejects ours (e.g. it restarted).
let reauth: (() => Promise<string>) | null = null;
export const setReauth = (f: (() => Promise<string>) | null) => {
  reauth = f;
};

export async function req<T>(method: string, path: string, body?: unknown, retried = false): Promise<T> {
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
  if (res.status === 401 && token && reauth && !retried) {
    token = await reauth();
    return req<T>(method, path, body, true);
  }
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
  source: { id: string; attribution: string | null; terms_url: string | null; retrieved_at: string | null; allowed_actions: string[] };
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


/* ---------- poster console / gate room / proof ---------- */

export interface RubricCriterion {
  id: string;
  text: string;
  kind: "must" | "nice";
  weight: number;
  evidence_types: string[];
}
export interface RubricDoc {
  version: number;
  criteria: RubricCriterion[];
  disallowed: string[];
}
export interface MyPosting {
  id: string;
  title: string;
  type: OppType;
  applicants: number;
  rubric: RubricDoc | null;
}
export interface RankedEvidence {
  criterion_id: string;
  met: "yes" | "partial" | "no" | "unknown";
  quote: string | null;
  source: string | null;
  confidence: number;
}
export interface RankedCandidate {
  alias: string;
  score_raw: number;
  qualifying_pct: number;
  ci_low: number;
  ci_high: number;
  n: number;
  rank: number;
  evidence: RankedEvidence[];
  gaps: string[];
  guard_flags: string[];
  recommendation: "shortlist" | "hold" | string;
  model_version: string;
  rubric_version: number;
  /** present on GET /ranking only */
  state?: string;
}
export interface RankingOut {
  opportunity_id: string;
  rubric_version?: number;
  results: RankedCandidate[];
  n?: number;
  note?: string;
}
export type DecisionAction = "shortlist" | "hold" | "decline" | "advance";
export interface DecisionOut {
  alias: string;
  state: string;
  agent_recommended: string | null;
  overrode_agent: boolean;
}

export interface GateCheck {
  value: unknown;
  passed: boolean;
  threshold: number;
}
export interface GateReport {
  name: string;
  passed: boolean;
  failed_gates: string[];
  gates: Record<string, GateCheck>;
  description: string;
  features: string;
  ndcg_at_10: number;
  ndcg_lift: { mean: number; ci: [number, number] };
  exposure_parity: { mean: number; by_group: Record<string, number>; worst_seed: number };
  ope: {
    mean_true_value: number;
    dr: { mean_estimate: number; mean_ci: [number, number]; mean_abs_rel_error: number; truth_inside_ci_in_seeds: string };
    dr_lift_vs_baseline: { mean: number; ci: [number, number] };
  };
}
export interface GateModel {
  id: string;
  candidate: string;
  status: string;
  approver: string | null;
  passed: boolean;
  failed_gates: string[];
  report: GateReport;
}
export interface Prereg {
  ndcg_k: number;
  alpha_ci: number;
  ndcg_lift_min: number;
  ope_dr_lift_min: number;
  exposure_parity_min: number;
}
export interface GateRun {
  simulated: boolean;
  label: string;
  run_id: string;
  created_at: string;
  run: {
    seeds: number[];
    seconds: number;
    baseline: { name: string; ndcg_at_10: number; exposure_parity: number; mean_true_value: number };
    preregistered: Prereg;
    data: { model: string; train_sessions_per_seed: number; under18_sessions_excluded_per_seed: number; rule: string };
  };
  models: GateModel[];
}

export interface IssuedCredential {
  id: string;
  ledger_seq: number;
  fact_id: string;
  verify_url: string;
  issuer_key: string;
  production_key: boolean;
}
export interface LedgerView {
  length: number;
  first_bad_seq: number | null;
  ok: boolean;
  head: string;
  merkle_root: string | null;
  simulated_tamper_seq: number | null;
  entries: { seq: number; kind: string; entry_hash: string; ts: string }[];
}

/** Name-swap probe: how many candidates move rank when name, gender and college are swapped. */
export interface ProbeSideOut { moved: number; mean_abs_rank_delta: number; max_rank_delta: number }
export interface NameSwapProbe {
  pairs: number;
  blind: ProbeSideOut;
  naive: ProbeSideOut;
}
interface ProbeSideRaw { applicants_moved: number; mean_rank_delta: number; max_rank_delta: number }

export interface SearchParams {
  q?: string;
  type?: OppType[];
  remote?: boolean;
  show_hidden?: boolean;
  hidden_only?: boolean;
  limit?: number;
  offset?: number;
}

/* ---------- endpoints ---------- */

/* ---- eval dashboard (GET /eval/latest, POST /eval/run); see backend/src/sevasetu/eval/run_all.py ---- */
export type EvalLabel = "measured" | "synthetic" | "simulated";
export interface EvalCi { mean: number; ci95: [number, number] }
export interface EvalSummaryRow { metric: string; value: string; n: string; label: string }
export interface EvalTruthGate {
  label: EvalLabel; n: number; n_faithful: number; method: string;
  catch_rate: number; caught: number; catch_rate_ci95: [number, number];
  false_flag_rate: number; false_flagged: number; false_flag_rate_ci95: [number, number];
  by_kind: Record<string, { caught: number; n: number; rate: number }>;
}
export interface EvalMatching {
  label: EvalLabel; n: number; pool_per_user: number; method: string;
  ndcg_at_10: Record<"ours" | "keyword" | "random", EvalCi>;
  precision_at_5: Record<"ours" | "keyword" | "random", EvalCi>;
  ndcg_lift_vs_keyword: number;
}
export interface EvalSprayArm { applications_per_user: number; expected_shortlists_per_user: number; applications_per_shortlist: number; shortlist_rate_per_application: number }
export interface EvalSpray {
  label: EvalLabel; n: number; method: string; spray: EvalSprayArm; mandate: EvalSprayArm;
  applications_cut_pct: number; shortlists_retained_pct: number;
}
export interface EvalGuardCounts { n: number; tp: number; fp: number; fn: number; tn: number; precision: number; recall: number }
export interface EvalGuard {
  label: EvalLabel; n: number; method: string; planted_pdfs: EvalGuardCounts;
  deepset_test: { skipped?: string; n?: number; label?: string; all?: { recall: number; fpr: number } };
}
export interface EvalNameSwap {
  label: EvalLabel; n: number; method: string;
  blind_max_rank_delta: number; blind_applicants_moved: number; naive_max_rank_delta: number; naive_applicants_moved: number;
}
export interface EvalCost {
  label: EvalLabel; mode: string; n: number; model: string; error: string | null; method: string;
  per_tailored_application: { n: number; inr: number; tokens_mean: number };
  per_ranked_pool: { applicants: number; llm_calls: number; tokens: number; inr: number };
}
export interface EvalVerify {
  label: EvalLabel; n: number; method: string; median_ms: number; p95_ms: number;
  full_chain_check_ms: number; full_chain_entries: number; tampered_credential_rejected: boolean;
}
export interface EvalResults {
  generated_at: string; quick: boolean; total_seconds: number;
  step_seconds: Record<string, number>; labels: Record<EvalLabel, string>;
  metrics: {
    truth_gate: EvalTruthGate; matching_vs_keyword: EvalMatching; spray_vs_mandate: EvalSpray; guard: EvalGuard;
    name_swap: EvalNameSwap; cost: EvalCost; time_to_verify: EvalVerify;
  };
  summary: EvalSummaryRow[];
}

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
    if (p.hidden_only) qs.set("hidden_only", "true");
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
  // poster console
  myPostings: () => req<{ org_id: string; items: MyPosting[] }>("GET", "/postings/mine"),
  putRubric: (id: string, criteria: RubricCriterion[], disallowed: string[]) =>
    req<{ id: string; version: number }>("PUT", `/postings/${encodeURIComponent(id)}/rubric`, { criteria, disallowed }),
  ranking: (id: string) => req<RankingOut>("GET", `/postings/${encodeURIComponent(id)}/ranking`),
  rank: (id: string) => req<RankingOut>("POST", `/postings/${encodeURIComponent(id)}/rank`),
  decide: (id: string, alias: string, action: DecisionAction, reason_code?: string) =>
    req<DecisionOut>("POST", `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(alias)}/decision`, { action, reason_code }),
  nameSwapProbe: async (id: string): Promise<NameSwapProbe> => {
    const r = await req<{ n: number; blind: ProbeSideRaw; naive_baseline: ProbeSideRaw }>(
      "POST", `/postings/${encodeURIComponent(id)}/probe/name-swap`);
    const side = (x: ProbeSideRaw): ProbeSideOut =>
      ({ moved: x.applicants_moved, mean_abs_rank_delta: x.mean_rank_delta, max_rank_delta: x.max_rank_delta });
    return { pairs: r.n, blind: side(r.blind), naive: side(r.naive_baseline) };
  },
  // gate room
  gatePrereg: () => req<{ simulated: boolean; label: string; preregistered: Prereg; note: string }>("GET", "/gate/preregistered"),
  gateLatest: () => req<GateRun>("GET", "/gate/runs/latest"),
  evalLatest: () => req<EvalResults>("GET", "/eval/latest"),
  evalRun: () => req<EvalResults>("POST", "/eval/run"),
  gateRun: (seeds?: number) => req<GateRun>("POST", "/gate/run", seeds ? { seeds } : {}),
  gateApprove: (modelId: string) => req<{ model: GateModel }>("POST", `/gate/models/${encodeURIComponent(modelId)}/approve`),
  // proof
  issueCredential: (b: { person_id: string; achievement: string; hours?: number | null; skills?: string[] }) =>
    req<IssuedCredential>("POST", "/credentials", b),
  ledger: (tamper_seq?: number) => req<LedgerView>("GET", `/ledger/verify${tamper_seq != null ? `?tamper_seq=${tamper_seq}` : ""}`),
};
