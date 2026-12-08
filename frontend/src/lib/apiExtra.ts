// Endpoints and types for the tailor / trap / resume-lab / teen-consent / team-agent screens.
// Kept apart from api.ts so the shared client file stays small.
import { ApiError, BASE, req, type FactSource } from "./api";

/* ---------- tailoring + trap ---------- */

export interface TailorLine {
  text: string;
  fact_ids: string[];
  sources: FactSource[];
}
export interface EarnOption {
  opportunity_id: string;
  title: string;
  type: string;
  org: string;
  skills: string[];
  apply_url: string | null;
  why: string;
}
export interface Violation {
  kind: string;
  token: string;
}
export interface Budget {
  calls: number;
  cached: boolean;
  tokens: number;
  latency_ms: number;
  total_ms: number;
  cost_inr: number;
  path: string;
}
export interface TailorResult {
  person_id: string;
  opportunity_id: string;
  opportunity_title: string;
  path: string;
  reason: string;
  resume: { bullets: TailorLine[] };
  cover_note: { greeting: string; lines: TailorLine[]; closing: string; text: string };
  gate: { checked: number; kept: number; dropped: number };
  rejected: { text: string; fact_ids: string[]; violations: Violation[] }[];
  gaps: { skill: string; claimed: boolean; message: string; earn_it: EarnOption[] }[];
  pack: { ready: boolean; external: boolean; apply_url: string | null; checklist: string[] };
  budget: Budget;
}
export interface TrapResult {
  person_id: string;
  opportunity_id: string;
  opportunity_title: string;
  required_skills: string[];
  missing_skills: string[];
  naive: {
    label: string;
    bullets: { text: string; flagged: boolean; violations: Violation[] }[];
    invented_skills: string[];
    unsupported: number;
  };
  ours: TailorResult;
  verdict: string;
}

/* ---------- resume lab ---------- */

export interface Box {
  block_id: number;
  page: number;
  bbox: [number, number, number, number];
  page_width: number;
  page_height: number;
}
export interface ParsedFact {
  id: string;
  kind: string;
  value: string;
  source: FactSource;
  confidence: number;
  evidence_ref: string;
  boxes: Box[];
}
export interface ParseMatch {
  opportunity_id: string;
  title: string;
  type: string;
  org: string;
  fit: number;
  apply_mode: string;
  apply_url: string | null;
  matched_skills: string[];
  missing_skills: string[];
}
export interface ParseResult {
  ok: boolean;
  pages: number;
  blocks: { id: number; page: number; bbox: [number, number, number, number]; text: string }[];
  facts: ParsedFact[];
  matches: ParseMatch[];
  guard: { flags: string[]; hostile: boolean; hidden_text: { kind: string; page: number | null; text: string }[]; note: string | null };
  extraction: { path: string; reason: string; ungrounded_dropped: string[] };
  budget: Budget;
}

/* ---------- consent ---------- */

export interface ConsentCreated {
  consent_id: string;
  status: string;
  parent_link: string;
  token: string;
  delivery: string;
}
export interface ConsentSummary {
  consent_id: string;
  status: "pending" | "approved" | "declined" | "withdrawn";
  teen_age: number;
  text: string;
  text_version: string;
  expires_at: string | null;
  needs: string[];
  note: string;
}
export interface ConsentDecision {
  consent_id: string;
  status: string;
  ledger_seq?: number;
  parent_check?: { masked_number: string; test_data: boolean };
  teen_check?: { masked_number: string; test_data: boolean };
}

/* ---------- teams ---------- */

export interface TeamExplanation {
  roles: Record<string, string>;
  language: string;
  skills: string[];
}
export interface TeamsResult {
  teams: string[][];
  explanations: TeamExplanation[];
  unplaced: string[];
  unplaced_reasons?: Record<string, string>;
  status: string;
}

/* ---------- analytics ---------- */

export interface SkillGap {
  skill: string;
  unlocks: number;
  unlocks_alone: number;
  by_type: Record<string, number>;
  pay_n: number;
  median_pay_inr_month: number | null;
  median_pay_delta_inr_month: number | null;
  examples: string[];
  learn_it: EarnOption[];
}
export interface SkillGaps {
  label: string;
  person_id: string;
  min_n: number;
  method: string;
  eligible_postings: number;
  reachable_now: number;
  one_or_two_skills_away: number;
  reachable_pay_n: number;
  reachable_median_pay_inr_month: number | null;
  total_unlocked: number;
  skills: SkillGap[];
}
export interface CoverageRow {
  area: string;
  seekers: number;
  opportunities: number;
  opps_per_100_seekers: number;
  flag: "gap" | "ok";
}
export interface Coverage {
  label: string;
  rows: CoverageRow[];
  min_people: number;
  gap_below: number;
  gaps: number;
  areas_total: number;
  areas_shown: number;
  areas_suppressed: number;
  seekers_total: number;
  seekers_in_suppressed_areas: number;
  remote_opportunities: number;
  unplaced_onsite_opportunities: number;
}

export const apiX = {
  tailor: (opportunity_id: string) => req<TailorResult>("POST", "/tailor", { opportunity_id }),
  tailorApplication: (appId: string) => req<TailorResult>("POST", `/applications/${encodeURIComponent(appId)}/tailor`),
  trap: (person_id = "p-aarti", opportunity_id = "demo-react") =>
    req<TrapResult>("GET", `/demo/trap?person_id=${encodeURIComponent(person_id)}&opportunity_id=${encodeURIComponent(opportunity_id)}`),

  /** Multipart upload; the API's 413/415/422 bodies carry {error, message}. */
  async parseResume(file: File | Blob, name = "resume.pdf"): Promise<ParseResult> {
    const fd = new FormData();
    fd.append("file", file, name);
    const res = await fetch(BASE + "/resume/parse", { method: "POST", body: fd });
    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = text;
    }
    if (!res.ok) throw new ApiError(res.status, (data as { detail?: unknown } | null)?.detail ?? data ?? res.statusText);
    return data as ParseResult;
  },

  requestConsent: (parent_email: string) => req<ConsentCreated>("POST", "/consents", { parent_email }),
  consentSummary: (token: string) => req<ConsentSummary>("GET", `/consents/link/${encodeURIComponent(token)}`),
  decide: (token: string, decision: "approve" | "decline", parent_qr?: string, teen_qr?: string) =>
    req<ConsentDecision>("POST", `/consents/link/${encodeURIComponent(token)}/decide`, { decision, parent_qr, teen_qr }),
  withdraw: (token: string) => req<{ consent_id: string; status: string; ledger_seq: number }>("POST", `/consents/link/${encodeURIComponent(token)}/withdraw`),
  demoQr: (name: string, dob: string, number: string) => req<{ qr: string; test_data: boolean }>("POST", "/demo/aadhaar-qr", { name, dob, number }),

  formTeams: (opportunity_id: string, member_ids: string[], organiser_led: boolean) =>
    req<TeamsResult>("POST", "/teams/form", { opportunity_id, member_ids, organiser_led }),
  repairTeams: (opportunity_id: string, member_ids: string[], teams: string[][], leaving_id: string, organiser_led: boolean) =>
    req<TeamsResult>("POST", "/teams/repair", { opportunity_id, member_ids, teams, leaving_id, organiser_led }),

  skillGaps: () => req<SkillGaps>("GET", "/me/skill-gaps"),
  coverage: () => req<Coverage>("GET", "/analytics/coverage"),
};

/** A friendly line for an API error, preferring the server's own message. */
export function errText(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.detail as { message?: string } | string | undefined;
    if (typeof d === "object" && d?.message) return d.message;
    if (typeof d === "string") return d;
    if (Array.isArray(e.detail)) return (e.detail as { msg?: string }[]).map((x) => x.msg).filter(Boolean).join("; ") || e.message;
    return e.message;
  }
  return e instanceof Error ? e.message : "Something went wrong";
}
