import { useState } from "react";
import { BadgeCheck, ExternalLink, FileText, Layers, Lock, MapPin, ShieldAlert, ShieldCheck, Wallet, CalendarClock } from "lucide-react";
import { api, ApiError, type Lane, type Opportunity } from "../lib/api";
import { compText, dateText, placeText, reasonText, TYPE_LABEL } from "../lib/format";
import { Badge, Button, cx } from "./ui";

const LANE: Record<Lane, { label: string; tone: "accent" | "info" | "neutral"; hint: string }> = {
  native: { label: "Native", tone: "accent", hint: "Posted on this platform. The agent can apply for you." },
  licensed: { label: "Licensed", tone: "info", hint: "From a licensed feed. We link out; you submit." },
  community: { label: "Community", tone: "neutral", hint: "Seen on a public listing. We link out; you submit." },
};

const ACTION_TEXT: Record<string, string> = {
  link_out: "We link to the original; you submit there",
  auto_apply: "Your agent can apply for you",
  rank: "Ranking",
  coach: "Coaching",
};

/** Terms Ledger entry for the source behind a card: what we may do with its data. */
function SourceTerms({ s }: { s: Opportunity["source"] }) {
  return (
    <details className="relative">
      <summary className="flex cursor-pointer list-none items-center gap-1 text-xs font-semibold text-muted hover:text-ink">
        <FileText className="size-3.5" /> Source terms
      </summary>
      <div className="absolute bottom-full left-0 z-10 mb-2 w-72 rounded-lg border border-line-strong bg-surface p-3 text-xs text-muted shadow-lg">
        {s.attribution && <p className="text-ink">{s.attribution}</p>}
        <p className="mt-2">
          <span className="font-bold">Terms: </span>
          {s.terms_url ? (
            <a href={s.terms_url} target="_blank" rel="noreferrer" className="break-all text-accent hover:underline">
              {s.terms_url}
            </a>
          ) : (
            "not published"
          )}
        </p>
        <p className="mt-1">
          <span className="font-bold">Retrieved: </span>
          {s.retrieved_at ? dateText(s.retrieved_at) : "date not recorded"}
        </p>
        {s.allowed_actions.length > 0 && (
          <ul className="mt-1 list-inside list-disc">
            {s.allowed_actions.map((a) => (
              <li key={a}>{ACTION_TEXT[a] ?? a.replace(/_/g, " ")}</li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

export default function OpportunityCard({ o }: { o: Opportunity }) {
  const [applied, setApplied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const blocked = o.eligibility && !o.eligibility.ok;
  const hidden = o.trust.score < 0.5;
  const injected = o.trust.reasons.includes("prompt_injection");
  const lane = LANE[o.lane];
  const comp = compText(o.comp);
  const native = o.apply.mode === "native";

  async function apply() {
    setBusy(true);
    setErr(null);
    try {
      await api.apply(o.id);
      setApplied(true);
    } catch (e) {
      setErr(e instanceof ApiError ? (e.code ? reasonText(e.code) : e.message) : "Could not apply");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      className={cx(
        "flex flex-col rounded-xl border bg-surface p-5 shadow-[0_1px_2px_rgba(19,32,29,0.04)] transition-shadow hover:shadow-md",
        hidden || injected ? "border-danger/40" : "border-line",
        blocked && "bg-paper/70",
      )}
      aria-disabled={blocked || undefined}
    >
      <div className={cx(blocked && "opacity-55")}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold uppercase tracking-wider text-muted">{TYPE_LABEL[o.type]}</span>
          <Badge tone={lane.tone} title={lane.hint}>
            {lane.label}
          </Badge>
          {o.copies > 1 && (
            <Badge tone="neutral" title="Duplicate copies of this posting are collapsed into this one card">
              <Layers className="size-3" /> Also seen on {o.copies - 1} {o.copies - 1 === 1 ? "source" : "sources"}
            </Badge>
          )}
        </div>
        <h3 className="mt-2 text-lg font-bold leading-snug">{o.title}</h3>
        <p className="mt-0.5 flex items-center gap-1.5 text-sm text-muted">
          {o.org.name}
          {o.org.verified && <BadgeCheck className="size-4 text-accent" aria-label="Verified organisation" />}
        </p>
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          <li className="flex items-center gap-1.5">
            <MapPin className="size-4" /> {placeText(o)}
          </li>
          {comp && (
            <li className="flex items-center gap-1.5">
              <Wallet className="size-4" /> {comp}
            </li>
          )}
          {o.valid_through && (
            <li className="flex items-center gap-1.5">
              <CalendarClock className="size-4" /> Closes {dateText(o.valid_through)}
            </li>
          )}
        </ul>
        {o.skills.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {o.skills.slice(0, 4).map((s) => (
              <span key={s} className="rounded-md bg-paper px-2 py-0.5 text-xs font-medium text-muted ring-1 ring-inset ring-line">
                {s}
              </span>
            ))}
          </div>
        )}
      </div>

      {(hidden || injected) && (
        <div className="mt-4 rounded-lg bg-danger-soft p-3 text-sm text-danger">
          <p className="flex items-center gap-1.5 font-bold">
            <ShieldAlert className="size-4" /> Scam Shield hid this from your feed
          </p>
          <ul className="mt-1 list-inside list-disc">
            {o.trust.reasons.map((r) => (
              <li key={r}>{reasonText(r)}</li>
            ))}
          </ul>
        </div>
      )}

      {blocked && (
        <div className="mt-4 flex items-center gap-2 rounded-lg bg-surface px-3 py-2 text-sm font-semibold text-muted ring-1 ring-line">
          <Lock className="size-4" /> {reasonText(o.eligibility!.reason)}
          <span className="font-normal text-faint">: you can look, not apply</span>
        </div>
      )}

      <div className="mt-auto flex items-center justify-between gap-3 pt-4">
        <span className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 text-xs text-faint" title={`Trust score ${o.trust.score.toFixed(2)}`}>
            {!hidden && !injected && <ShieldCheck className="size-4 text-accent" />}
            {!hidden && !injected && "Scam Shield clear"}
          </span>
          {o.lane !== "native" && <SourceTerms s={o.source} />}
        </span>
        {blocked || hidden || injected ? null : applied ? (
          <Badge tone="accent">Application sent</Badge>
        ) : native ? (
          <Button size="sm" onClick={apply} busy={busy}>
            Apply
          </Button>
        ) : (
          <a href={o.apply.url ?? "#"} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline">
            Open original <ExternalLink className="size-4" />
          </a>
        )}
      </div>
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </article>
  );
}
