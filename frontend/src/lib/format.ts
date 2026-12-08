import type { Comp, Opportunity } from "./api";

const REASONS: Record<string, string> = {
  // agent policy
  ok: "Meets your mandate",
  duplicate: "Duplicate of a posting you already applied to",
  cap_daily_reached: "Daily cap reached",
  cap_weekly_reached: "Weekly cap reached",
  cap_per_org_reached: "Cap per organisation reached",
  budget_lower_value: "Lower value than the picks inside your budget",
  external_posting_human_submits: "Applies on its own site: your pack is ready, you submit",
  high_stakes_needs_click: "High stakes: needs your click",
  needs_approval: "Needs your approval",
  location_not_in_mandate: "Location is outside your mandate",
  type_not_in_mandate: "Type is outside your mandate",
  org_excluded: "Organisation is on your exclude list",
  pay_below_floor: "Pay is below your floor",
  mandate_expired: "Your mandate has expired",
  closed: "Posting is closed",
  posting_injection: "Posting tried to instruct the agent: ignored",
  prompt_injection: "Posting tried to instruct the agent: ignored",
  age_18_plus: "18+ only",
  // Scam Shield
  asks_for_fee: "Asks for a fee up front",
  asks_for_id_or_otp: "Asks for ID numbers or an OTP",
  chat_app_only_contact: "Contact only through a chat app",
  earn_per_day_pitch: "Unrealistic earnings pitch",
  urgency_pressure: "Pressure to act immediately",
  free_mail_company: "Company uses a free mail address",
  pay_far_above_benchmark: "Pay far above the market for this work",
  // eligibility
  under_15: "Under 15",
  waiting_for_parent: "Waiting for a parent to approve",
};

export function reasonText(code: string): string {
  if (REASONS[code]) return REASONS[code];
  const m = /^fit_([\d.]+)_below_([\d.]+)$/.exec(code);
  if (m) return `Fit ${m[1]} is below your minimum ${m[2]}`;
  const age = /^age_(\d+)_plus$/.exec(code);
  if (age) return `${age[1]}+ only`;
  return code.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

export const TYPE_LABEL: Record<string, string> = {
  volunteering: "Volunteering",
  hackathon: "Hackathon",
  competition: "Competition",
  learning: "Learning",
  freelance: "Freelance",
  internship: "Internship",
  job: "Job",
};

export const STATE_LABEL: Record<string, string> = {
  draft: "Draft",
  needs_approval: "Needs your approval",
  submitted: "Submitted",
  viewed: "Viewed by poster",
  shortlisted: "Shortlisted",
  held: "On hold",
  advanced: "Advanced",
  offered: "Offer made",
  accepted: "Accepted",
  declined: "Not selected",
  withdrawn: "Withdrawn",
  skipped: "Skipped",
  closed: "Closed",
};

export const pct = (n: number, d = 0) => `${n.toFixed(d)}%`;

export function compText(c: Comp | null): string | null {
  if (!c || c.kind === "unpaid" || (c.min == null && c.max == null)) return c?.kind === "unpaid" ? "Unpaid" : null;
  const n = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(v % 1000 ? 1 : 0)}k` : String(v));
  const range = c.min != null && c.max != null && c.min !== c.max ? `${n(c.min)} to ${n(c.max)}` : n((c.max ?? c.min) as number);
  const per = c.period && c.period !== "one_time" ? ` per ${c.period}` : c.period === "one_time" ? " one-time" : "";
  const kind = c.kind === "prize" ? "Prize " : "";
  return `${kind}₹${range}${per}`;
}

export function placeText(o: Opportunity): string {
  if (o.location.remote) return "Remote";
  return [o.location.city, o.location.state].filter(Boolean).join(", ") || "Anywhere";
}

export function dateText(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export const initials = (s: string) =>
  s
    .split(/\s+/)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
