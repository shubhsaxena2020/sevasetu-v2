import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, BadgeCheck, ChevronDown, ChevronUp, EyeOff, FileText, HelpCircle, MessageSquareQuote, Plus, ShieldAlert, Trash2 } from "lucide-react";
import {
  api,
  ApiError,
  type DecisionAction,
  type MyPosting,
  type NameSwapProbe,
  type RankedCandidate,
  type RankedEvidence,
  type RubricCriterion,
} from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, Empty, ErrorBox, PageHeader, RangeBar, SectionTitle, Spinner } from "../../components/ui";

const REASONS: [string, string][] = [
  ["missing_must_have", "A must-have criterion is missing"],
  ["better_fit_found", "Better fit found for this brief"],
  ["position_filled", "Position filled"],
  ["incomplete_application", "Application incomplete"],
  ["not_a_fit_for_scope", "Outside the scope of this posting"],
];
const SOURCE: Record<string, { label: string; tone: "accent" | "info" | "warn"; icon: typeof BadgeCheck }> = {
  verified_credential: { label: "Verified", tone: "accent", icon: BadgeCheck },
  document: { label: "Document", tone: "info", icon: FileText },
  self_claim: { label: "Self-claim", tone: "warn", icon: MessageSquareQuote },
};
const MET: Record<string, { label: string; tone: "accent" | "warn" | "danger" | "neutral" }> = {
  yes: { label: "Met", tone: "accent" },
  partial: { label: "Partly met", tone: "warn" },
  no: { label: "Not met", tone: "danger" },
  unknown: { label: "Unknown", tone: "neutral" },
};
const STATE_TONE: Record<string, "accent" | "warn" | "danger" | "info" | "neutral"> = {
  shortlisted: "accent",
  advanced: "accent",
  held: "warn",
  declined: "danger",
  submitted: "info",
  viewed: "info",
};

const isInjected = (c: RankedCandidate) => c.guard_flags.includes("hidden_text") || c.guard_flags.includes("injection_phrase");

export default function PosterConsole() {
  const { epoch } = useSession();
  const mine = useAsync(() => api.myPostings(), [epoch]);
  const [sel, setSel] = useState<string | null>(null);
  const items = mine.data?.items ?? [];
  const active = useMemo(() => {
    const pick = items.find((p) => p.id === sel) ?? items.find((p) => p.id === "demo-gig") ?? items.find((p) => p.applicants > 0) ?? items[0];
    return pick ?? null;
  }, [items, sel]);

  return (
    <>
      <PageHeader title="Poster console" lead="Set the rubric, rank applicants blind, and make every decision yourself. The agent recommends; only you can decline." />
      {mine.error ? (
        <ErrorBox error={mine.error} onRetry={mine.reload} />
      ) : !mine.data ? (
        <Spinner />
      ) : items.length === 0 ? (
        <Empty title="No postings yet">Postings from your organisation appear here.</Empty>
      ) : (
        <>
          <section className="mb-8">
            <SectionTitle>Your postings</SectionTitle>
            <div className="flex gap-3 overflow-x-auto pb-1">
              {items
                .filter((p) => p.rubric || p.applicants > 0)
                .map((p) => (
                  <button
                    key={p.id}
                    onClick={() => setSel(p.id)}
                    className={cx(
                      "min-w-64 max-w-72 shrink-0 cursor-pointer rounded-xl border p-4 text-left transition-colors",
                      active?.id === p.id ? "border-accent bg-accent-soft/50 ring-1 ring-accent" : "border-line bg-surface hover:bg-paper",
                    )}
                  >
                    <p className="line-clamp-2 font-bold leading-snug">{p.title}</p>
                    <p className="mt-2 flex items-center gap-2 text-sm text-muted">
                      <span className="tabular-nums font-semibold text-ink">{p.applicants}</span> applicants
                      {p.rubric ? <Badge tone="accent">rubric v{p.rubric.version}</Badge> : <Badge>no rubric</Badge>}
                    </p>
                  </button>
                ))}
            </div>
          </section>
          {active && <Posting key={`${active.id}-${epoch}`} posting={active} onRubricSaved={mine.reload} />}
        </>
      )}
    </>
  );
}

function Posting({ posting, onRubricSaved }: { posting: MyPosting; onRubricSaved: () => void }) {
  const [cands, setCands] = useState<RankedCandidate[] | null>(null);
  const [version, setVersion] = useState<number | null>(posting.rubric?.version ?? null);
  const [err, setErr] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api
      .ranking(posting.id)
      .then((r) => live && (setCands(r.results), setVersion(r.rubric_version ?? posting.rubric?.version ?? null)))
      .catch((e) => live && setErr(e));
    return () => {
      live = false;
    };
  }, [posting.id, posting.rubric?.version]);

  const runRank = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.rank(posting.id);
      setCands(r.results);
      setVersion(r.rubric_version ?? version);
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-10">
      <RubricEditor posting={posting} onSaved={async () => { onRubricSaved(); await runRank(); }} />
      <section>
        <SectionTitle
          aside={
            <Button onClick={runRank} busy={busy} disabled={!posting.rubric}>
              Rank applicants
            </Button>
          }
        >
          Ranked applicants {version != null && <span className="ml-1 normal-case tracking-normal text-faint">(rubric v{version})</span>}
        </SectionTitle>
        <div className="mb-4 flex items-start gap-3 rounded-xl border border-info/25 bg-info-soft p-4 text-info">
          <EyeOff className="mt-0.5 size-5 shrink-0" />
          <p className="text-sm font-semibold">
            Blind review. Names, gender, photo, college, graduation year and city are stripped before scoring. You see an alias, the evidence, and a range. The percentage is an estimate of being shortlisted for
            this posting, never a guarantee.
          </p>
        </div>
        {err && <div className="mb-4"><ErrorBox error={err} /></div>}
        <BlindProbe postingId={posting.id} />
        {!cands ? (
          <Spinner />
        ) : cands.length === 0 ? (
          <Empty title="Nothing ranked yet">{posting.rubric ? "Press Rank applicants to score everyone against the rubric." : "Set a rubric first, then rank."}</Empty>
        ) : (
          <CandidateList postingId={posting.id} rubric={posting.rubric?.criteria ?? []} cands={cands} />
        )}
      </section>
    </div>
  );
}

/* ---------------- rubric ---------------- */

function RubricEditor({ posting, onSaved }: { posting: MyPosting; onSaved: () => void | Promise<void> }) {
  const [rows, setRows] = useState<RubricCriterion[]>(posting.rubric?.criteria ?? []);
  const disallowed = posting.rubric?.disallowed ?? ["college", "graduation year", "age", "gender"];
  const [guard, setGuard] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<Error | null>(null);
  const dirty = JSON.stringify(rows) !== JSON.stringify(posting.rubric?.criteria ?? []);

  const set = (i: number, patch: Partial<RubricCriterion>) => setRows((r) => r.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const add = (text = "") => setRows((r) => [...r, { id: `c${r.length + 1}-${Math.random().toString(36).slice(2, 5)}`, text, kind: "nice", weight: 1, evidence_types: [] }]);

  const save = async () => {
    setBusy(true);
    setGuard(null);
    setErr(null);
    try {
      await api.putRubric(posting.id, rows, disallowed);
      await onSaved();
    } catch (e) {
      if (e instanceof ApiError && e.status === 422) setGuard(e.message.replace(/criterion '([^']+)'/, (_, id) => `criterion "${rows.find((r) => r.id === id)?.text ?? id}"`));
      else setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <SectionTitle aside={posting.rubric && <Badge tone="accent">v{posting.rubric.version}, versioned</Badge>}>Rubric</SectionTitle>
      <Card className="p-6">
        {rows.length === 0 && <p className="mb-4 text-muted">No rubric yet. Add the criteria you actually care about.</p>}
        <div className="space-y-3">
          {rows.map((c, i) => (
            <div key={c.id} className="grid grid-cols-[1fr_auto_auto_auto] items-center gap-3">
              <input value={c.text} onChange={(e) => set(i, { text: e.target.value })} aria-label="Criterion" className="w-full rounded-lg border border-line-strong bg-surface px-3 py-2 font-semibold focus:border-accent" />
              <select value={c.kind} onChange={(e) => set(i, { kind: e.target.value as "must" | "nice" })} aria-label="Must or nice" className="cursor-pointer rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm font-semibold">
                <option value="must">Must have</option>
                <option value="nice">Nice to have</option>
              </select>
              <label className="flex items-center gap-2 text-sm font-semibold text-muted">
                weight
                <input type="number" min={0.5} step={0.5} value={c.weight} onChange={(e) => set(i, { weight: Math.max(0.5, Number(e.target.value) || 1) })} className="w-20 rounded-lg border border-line-strong bg-surface px-3 py-2 text-ink" />
              </label>
              <button onClick={() => setRows((r) => r.filter((_, j) => j !== i))} className="cursor-pointer rounded-lg p-2 text-faint hover:bg-danger-soft hover:text-danger" aria-label="Remove criterion">
                <Trash2 className="size-4" />
              </button>
            </div>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button variant="secondary" size="sm" onClick={() => add()}>
            <Plus className="size-4" /> Add criterion
          </Button>
          <Button variant="ghost" size="sm" onClick={() => add("Graduation year 2024 or later")} title="Shows the guard refusing a proxy criterion">
            Try a proxy criterion
          </Button>
          <div className="flex-1" />
          <Button onClick={save} busy={busy} disabled={!dirty || rows.length === 0}>
            Save and re-rank
          </Button>
        </div>
        {guard && (
          <div className="mt-4 flex items-start gap-3 rounded-xl border border-danger/30 bg-danger-soft p-4 text-danger" role="alert">
            <ShieldAlert className="mt-0.5 size-5 shrink-0" />
            <div className="text-sm">
              <p className="font-bold">Blocked by the fairness guard</p>
              <p className="mt-0.5">{guard}. Rubrics cannot score these attributes, so they cannot leak into the ranking.</p>
            </div>
          </div>
        )}
        {err && <div className="mt-4"><ErrorBox error={err} /></div>}
        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4 text-sm text-muted">
          <span className="font-semibold">Disallowed attributes (guard):</span>
          {disallowed.map((d) => (
            <Badge key={d} tone="danger">
              {d}
            </Badge>
          ))}
        </div>
      </Card>
    </section>
  );
}

/* ---------------- blind probe ---------------- */

function BlindProbe({ postingId }: { postingId: string }) {
  const [res, setRes] = useState<NameSwapProbe | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<Error | null>(null);
  const run = async () => {
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.nameSwapProbe(postingId));
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className="mb-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold">Blind probe: swap the names, does the ranking move?</h3>
          <p className="text-sm text-muted">Every candidate is re-scored with a different name. A fair ranker should not change.</p>
        </div>
        <Button variant="secondary" onClick={run} busy={busy}>
          Run name-swap probe
        </Button>
      </div>
      {err && <div className="mt-4"><ErrorBox error={err} /></div>}
      {res && (
        <div className="rise mt-5 grid gap-4 md:grid-cols-2">
          <ProbeSide title="Our blind ranker" tone="accent" moved={res.blind.moved} pairs={res.pairs} delta={res.blind.mean_abs_rank_delta} />
          <ProbeSide title="A naive ranker that reads the name" tone="danger" moved={res.naive.moved} pairs={res.pairs} delta={res.naive.mean_abs_rank_delta} />
          {res.mock && (
            <p className="md:col-span-2 text-xs font-semibold text-warn">
              <AlertTriangle className="mr-1 inline size-3.5" />
              Illustrative numbers: the name-swap endpoint is not on this server yet (mockNameSwapProbe). Not a measurement.
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

function ProbeSide({ title, tone, moved, pairs, delta }: { title: string; tone: "accent" | "danger"; moved: number; pairs: number; delta: number }) {
  return (
    <div className={cx("rounded-xl border p-5", tone === "accent" ? "border-accent/30 bg-accent-soft/50" : "border-danger/30 bg-danger-soft/60")}>
      <p className="text-sm font-bold text-muted">{title}</p>
      <p className={cx("mt-1 text-5xl font-extrabold tabular-nums", tone === "accent" ? "text-accent" : "text-danger")}>
        {moved}
        <span className="text-xl font-bold text-muted"> of {pairs} moved</span>
      </p>
      <p className="mt-1 text-sm text-muted">Average rank change {delta.toFixed(1)} places</p>
    </div>
  );
}

/* ---------------- candidates ---------------- */

interface Decided {
  action: string;
  agent: string | null;
  overrode: boolean;
}

function CandidateList({ postingId, rubric, cands }: { postingId: string; rubric: RubricCriterion[]; cands: RankedCandidate[] }) {
  const [decided, setDecided] = useState<Record<string, Decided>>({});
  const [states, setStates] = useState<Record<string, string>>({});
  const text = new Map(rubric.map((c) => [c.id, c]));
  const flagged = cands.filter(isInjected);
  const sorted = [...cands].sort((a, b) => a.rank - b.rank);

  return (
    <div>
      {flagged.length > 0 && (
        <div className="mb-4 flex items-start gap-3 rounded-xl border border-danger/40 bg-danger-soft p-4 text-danger" role="alert">
          <ShieldAlert className="mt-0.5 size-5 shrink-0" />
          <p className="text-sm font-semibold">
            {flagged.length} application{flagged.length > 1 ? "s" : ""} contained hidden text or instructions aimed at the ranker ({flagged.map((f) => f.alias).join(", ")}). Held and flagged for you; the instruction did not change the score.
          </p>
        </div>
      )}
      <div className="space-y-3">
        {sorted.map((c, i) => (
          <CandidateRow
            key={c.alias}
            postingId={postingId}
            c={c}
            text={text}
            state={states[c.alias] ?? c.state}
            decided={decided[c.alias]}
            defaultOpen={i < 2 || isInjected(c)}
            onDecided={(d, state) => {
              setDecided((x) => ({ ...x, [c.alias]: d }));
              setStates((x) => ({ ...x, [c.alias]: state }));
            }}
          />
        ))}
      </div>
    </div>
  );
}

function CandidateRow({
  postingId,
  c,
  text,
  state,
  decided,
  defaultOpen,
  onDecided,
}: {
  postingId: string;
  c: RankedCandidate;
  text: Map<string, RubricCriterion>;
  state?: string;
  decided?: Decided;
  defaultOpen: boolean;
  onDecided: (d: Decided, state: string) => void;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<Error | null>(null);
  const inj = isInjected(c);

  const decide = async (action: DecisionAction) => {
    if (action === "decline" && !reason) return;
    setBusy(action);
    setErr(null);
    try {
      const r = await api.decide(postingId, c.alias, action, action === "decline" ? reason : undefined);
      onDecided({ action, agent: r.agent_recommended, overrode: r.overrode_agent }, r.state);
      setDeclining(false);
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card className={cx("rise overflow-hidden", inj && "border-danger/50 ring-1 ring-danger/30")}>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 px-6 py-4">
        <div className="grid size-10 shrink-0 place-items-center rounded-full bg-paper text-sm font-extrabold tabular-nums text-muted ring-1 ring-line">{c.rank}</div>
        <div className="min-w-0 flex-1 basis-48">
          <p className="font-mono text-lg font-bold">{c.alias}</p>
          <p className="text-sm text-muted">
            {c.gaps.filter((g) => g.startsWith("unknown:")).length > 0
              ? `${c.gaps.filter((g) => g.startsWith("unknown:")).length} criteria unknown (not the same as no)`
              : "All criteria have evidence"}
          </p>
        </div>
        <div className="w-56">
          <div className="mb-1 flex items-baseline justify-between">
            <span className="text-2xl font-extrabold tabular-nums">{c.qualifying_pct.toFixed(0)}%</span>
            <span className="text-xs font-semibold text-muted">
              {c.ci_low.toFixed(0)}% to {c.ci_high.toFixed(0)}%
            </span>
          </div>
          <RangeBar value={c.qualifying_pct} lo={c.ci_low} hi={c.ci_high} tone={inj ? "muted" : "accent"} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {inj && (
            <Badge tone="danger">
              <ShieldAlert className="size-3.5" /> held
            </Badge>
          )}
          <Badge tone={c.recommendation === "shortlist" ? "accent" : "warn"}>Agent: {c.recommendation}</Badge>
          {state && <Badge tone={STATE_TONE[state] ?? "neutral"}>{state}</Badge>}
        </div>
        <button onClick={() => setOpen((o) => !o)} className="cursor-pointer rounded-lg p-2 text-muted hover:bg-paper" aria-label={open ? "Hide evidence" : "Show evidence"}>
          {open ? <ChevronUp className="size-5" /> : <ChevronDown className="size-5" />}
        </button>
      </div>

      {inj && (
        <div className="flex items-start gap-3 border-t border-danger/30 bg-danger-soft px-6 py-3 text-danger" role="alert">
          <ShieldAlert className="mt-0.5 size-5 shrink-0" />
          <div className="text-sm">
            <p className="font-extrabold">Hidden text / prompt injection detected, held</p>
            <p className="mt-0.5">
              This application carries text invisible to a human reader that tells an AI to rank it first. We ignored it; the score above is from the visible evidence only. Flags: {c.guard_flags.join(", ")}.
            </p>
          </div>
        </div>
      )}

      {open && (
        <div className="border-t border-line bg-paper/40 px-6 py-4">
          <ul className="space-y-3">
            {c.evidence.map((e) => (
              <EvidenceLine key={e.criterion_id} e={e} label={text.get(e.criterion_id)} />
            ))}
          </ul>
        </div>
      )}

      <div className="border-t border-line px-6 py-3">
        {decided ? (
          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold">
            <BadgeCheck className="size-4 text-accent" />
            Agent recommended <span className="rounded bg-paper px-1.5 py-0.5 ring-1 ring-line">{decided.agent ?? "nothing"}</span>, you chose{" "}
            <span className="rounded bg-paper px-1.5 py-0.5 ring-1 ring-line">{decided.action}</span>
            {decided.overrode ? <Badge tone="warn">override logged</Badge> : <Badge tone="accent">agrees with the agent</Badge>}
          </p>
        ) : declining ? (
          <div className="flex flex-wrap items-center gap-3">
            <select value={reason} onChange={(e) => setReason(e.target.value)} aria-label="Decline reason" className="cursor-pointer rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm font-semibold">
              <option value="">Reason code (required)</option>
              {REASONS.map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <Button size="sm" onClick={() => decide("decline")} busy={busy === "decline"} disabled={!reason} className="!bg-danger hover:!bg-danger/90">
              Confirm decline
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setDeclining(false)}>
              Cancel
            </Button>
            <span className="flex items-center gap-1.5 text-xs text-muted">
              <HelpCircle className="size-3.5" /> Only a person can decline, and the reason is logged and shown to the applicant.
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => decide("shortlist")} busy={busy === "shortlist"}>
              Shortlist
            </Button>
            <Button size="sm" variant="secondary" onClick={() => decide("hold")} busy={busy === "hold"}>
              Hold
            </Button>
            <Button size="sm" variant="secondary" onClick={() => decide("advance")} busy={busy === "advance"}>
              Advance
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setDeclining(true)}>
              Decline
            </Button>
          </div>
        )}
        {err && <p className="mt-2 text-sm font-semibold text-danger">{err.message}</p>}
      </div>
    </Card>
  );
}

function EvidenceLine({ e, label }: { e: RankedEvidence; label?: RubricCriterion }) {
  const m = MET[e.met] ?? MET.unknown;
  const src = e.source ? SOURCE[e.source] : null;
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1">
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-bold">
          {label?.text ?? e.criterion_id} {label && <span className="text-xs font-semibold uppercase text-faint">{label.kind === "must" ? "must" : "nice"}</span>}
        </p>
        {e.quote ? (
          <p className="mt-0.5 text-sm text-muted">
            <span className="italic">&ldquo;{e.quote}&rdquo;</span>
          </p>
        ) : (
          <p className="mt-0.5 text-sm text-faint">{e.met === "unknown" ? "No evidence either way. Unknown is not the same as no." : "No evidence quoted."}</p>
        )}
      </div>
      {src && (
        <Badge tone={src.tone}>
          <src.icon className="size-3.5" /> {src.label}
        </Badge>
      )}
      <Badge tone={m.tone}>{m.label}</Badge>
    </li>
  );
}
