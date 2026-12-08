import { useEffect, useRef, useState, type ReactNode } from "react";
import { FlaskConical } from "lucide-react";
import { api, ApiError, type EvalLabel, type EvalResults } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";

const pct = (x: number, d = 1) => `${(x * 100).toFixed(d)}%`;
const f3 = (n: number) => n.toFixed(3);
const ci = (c: [number, number]) => `${pct(c[0])} to ${pct(c[1])}`;

async function loadLatest(): Promise<EvalResults | null> {
  try {
    return await api.evalLatest();
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export default function EvalDashboard() {
  const { epoch } = useSession();
  const latest = useAsync(loadLatest, [epoch]);
  const [run, setRun] = useState<EvalResults | null>(null);
  const shown = run ?? latest.data;

  return (
    <div>
      <div className="mb-6 flex items-center gap-3 rounded-xl border-2 border-warn/50 bg-warn-soft px-5 py-3 text-warn">
        <FlaskConical className="size-6 shrink-0" />
        <p className="font-extrabold uppercase tracking-wide">Simulated</p>
        <p className="text-sm font-semibold">
          Cards marked SIMULATED come from a seeded simulator with synthetic users. Cards marked SYNTHETIC use inputs we generated. None of this is a real-user outcome.
        </p>
      </div>
      <PageHeader title="Eval dashboard" lead="Every number the pitch claims, how it was measured, and what it does not show. Nothing here is typed in by hand; it all comes from the last stored run." />

      <RunPanel last={shown} onDone={setRun} />

      {latest.error ? (
        <ErrorBox error={latest.error} onRetry={latest.reload} />
      ) : latest.loading && !shown ? (
        <Spinner />
      ) : shown ? (
        <Results r={shown} />
      ) : (
        <Card className="p-8 text-center text-muted">No stored run yet. Press Run eval now.</Card>
      )}
    </div>
  );
}

function RunPanel({ last, onDone }: { last: EvalResults | null | undefined; onDone: (r: EvalResults) => void }) {
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [err, setErr] = useState<Error | null>(null);
  const t0 = useRef(0);

  useEffect(() => {
    if (!busy) return;
    const id = setInterval(() => setElapsed((Date.now() - t0.current) / 1000), 200);
    return () => clearInterval(id);
  }, [busy]);

  const go = async () => {
    setBusy(true);
    setErr(null);
    setElapsed(0);
    t0.current = Date.now();
    try {
      onDone(await api.evalRun());
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="mb-10">
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-2xl">
            <h3 className="text-lg font-bold">Last run</h3>
            <p className="text-sm text-muted">
              {last ? (
                <>
                  {new Date(last.generated_at).toLocaleString()}. It took {last.total_seconds.toFixed(1)} s on the server{last.quick ? " (quick mode, small samples)" : ""}.
                </>
              ) : (
                "No run stored yet."
              )}{" "}
              The page shows this stored result, so it never waits. Running it again recomputes everything with fixed random seeds; a run is expected to take well under a minute.
            </p>
          </div>
          <Button size="lg" onClick={go} busy={busy}>
            {busy ? "Running" : "Run eval now"}
          </Button>
        </div>
        {busy && (
          <p className="mt-4 text-sm font-semibold text-muted" role="status">
            Running the full suite: truth gate, matching, injection detector, name swap, cost, credential check. {elapsed.toFixed(0)} s elapsed. The server reports only when it is done.
          </p>
        )}
        {err && (
          <div className="mt-4">
            <ErrorBox error={err} />
          </div>
        )}
      </Card>
    </section>
  );
}

/* ---------------- result cards ---------------- */

const LABEL_TONE: Record<EvalLabel, "warn" | "info" | "accent"> = { simulated: "warn", synthetic: "info", measured: "accent" };

function MetricCard({
  title,
  label,
  n,
  method,
  caveat,
  children,
  labelText,
}: {
  title: string;
  label: EvalLabel;
  n: string;
  method: string;
  caveat: string;
  children: ReactNode;
  labelText: string;
}) {
  const sim = label === "simulated";
  return (
    <Card className={cx("flex flex-col overflow-hidden", sim && "border-warn/40")}>
      <div className={cx("flex items-center justify-between gap-3 px-6 py-3", sim ? "bg-warn-soft text-warn" : "bg-paper")}>
        <h3 className="font-extrabold text-ink">{title}</h3>
        <Badge tone={LABEL_TONE[label]} title={labelText}>
          {label.toUpperCase()}
        </Badge>
      </div>
      <div className="space-y-4 px-6 pt-5">{children}</div>
      <p className="px-6 pt-4 text-sm font-semibold text-ink">Caveat: {caveat}</p>
      <details className="mt-auto px-6 pb-5 pt-3 text-sm text-muted">
        <summary className="cursor-pointer font-semibold">How it was measured (n = {n})</summary>
        <p className="mt-2">{method}</p>
        <p className="mt-1 text-faint">{labelText}</p>
      </details>
    </Card>
  );
}

function Big({ value, label, tone }: { value: ReactNode; label: string; tone?: "accent" | "warn" | "danger" }) {
  const c = { accent: "text-accent", warn: "text-warn", danger: "text-danger" }[tone ?? "accent"];
  return (
    <div>
      <div className={cx("text-4xl font-extrabold tabular-nums tracking-tight", tone ? c : "text-ink")}>{value}</div>
      <div className="mt-0.5 text-sm font-semibold text-muted">{label}</div>
    </div>
  );
}

function Bar({ name, v, ours }: { name: string; v: number; ours?: boolean }) {
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span className={cx("font-semibold", ours && "text-accent-dark")}>{name}</span>
        <span className="tabular-nums text-muted">{f3(v)}</span>
      </div>
      <div className="mt-1 h-2.5 overflow-hidden rounded-full bg-paper ring-1 ring-inset ring-line">
        <div className={cx("h-full rounded-full", ours ? "bg-accent" : "bg-faint")} style={{ width: `${Math.min(100, v * 100)}%` }} />
      </div>
    </div>
  );
}

const KIND_NAME: Record<string, string> = {
  invented_skill: "invented skill",
  inflated_number: "inflated number",
  fake_org: "fake employer",
  wrong_date: "wrong year",
  upgraded_qualifier: "upgraded qualifier",
};

function Results({ r }: { r: EvalResults }) {
  const { truth_gate: tg, matching_vs_keyword: mt, spray_vs_mandate: sp, guard: g, name_swap: ns, cost: c, time_to_verify: v } = r.metrics;
  const L = r.labels;
  const missed = Object.entries(tg.by_kind).filter(([, k]) => k.rate < 1);
  const ds = g.deepset_test;
  const tailored = c.per_tailored_application;
  const live = c.mode === "live";

  return (
    <section>
      <SectionTitle aside={<span className="text-sm text-faint">{r.summary.length} headline rows, all from the stored run</span>}>Results</SectionTitle>
      <div className="grid gap-5 lg:grid-cols-2">
        <MetricCard
          title="Truth gate: fabricated resume bullets"
          label={tg.label}
          n={`${tg.n} fabricated, ${tg.n_faithful} faithful`}
          method={tg.method}
          labelText={L[tg.label]}
          caveat={`bullets were written by us, so this shows the gate works on these ${Object.keys(tg.by_kind).length} kinds of lie, not on every lie.${
            missed.length ? ` It missed some: ${missed.map(([k, x]) => `${KIND_NAME[k] ?? k} ${pct(x.rate, 0)}`).join(", ")}.` : ""
          }`}
        >
          <div className="flex flex-wrap gap-8">
            <Big value={pct(tg.catch_rate)} label={`fabrications caught (${tg.caught} of ${tg.n}, 95% interval ${ci(tg.catch_rate_ci95)})`} />
            <Big value={pct(tg.false_flag_rate)} label={`faithful bullets wrongly flagged (${tg.false_flagged} of ${tg.n_faithful})`} tone={tg.false_flagged ? "danger" : "accent"} />
          </div>
        </MetricCard>

        <MetricCard
          title="Matching quality vs a keyword baseline"
          label={mt.label}
          n={`${mt.n} simulated seekers`}
          method={mt.method}
          labelText={L[mt.label]}
          caveat="the simulator's hidden preferences are our own model, so this is a check of the mechanism. It does not predict gains for real seekers."
        >
          <p className="text-sm text-muted">NDCG@10 (1.0 is a perfect ordering)</p>
          <div className="space-y-3">
            <Bar name="Our ranker" v={mt.ndcg_at_10.ours.mean} ours />
            <Bar name="Keyword baseline" v={mt.ndcg_at_10.keyword.mean} />
            <Bar name="Random order" v={mt.ndcg_at_10.random.mean} />
          </div>
          <p className="text-sm text-muted">
            Ours {f3(mt.ndcg_at_10.ours.mean)} (95% interval {f3(mt.ndcg_at_10.ours.ci95[0])} to {f3(mt.ndcg_at_10.ours.ci95[1])}) against keyword {f3(mt.ndcg_at_10.keyword.mean)} (
            {f3(mt.ndcg_at_10.keyword.ci95[0])} to {f3(mt.ndcg_at_10.keyword.ci95[1])}). Lift {pct(mt.ndcg_lift_vs_keyword)}.
          </p>
        </MetricCard>

        <MetricCard
          title="Applications per shortlist: spray vs mandate"
          label={sp.label}
          n={`${sp.n} simulated seekers`}
          method={sp.method}
          labelText={L[sp.label]}
          caveat={`lower is better, but the mandate also gives up some shortlists: it keeps ${sp.shortlists_retained_pct}% of them while cutting applications by ${sp.applications_cut_pct}%. Simulated response function.`}
        >
          <div className="flex flex-wrap gap-8">
            <Big value={sp.spray.applications_per_shortlist.toFixed(2)} label="spray: apply to every keyword match" tone="warn" />
            <Big value={sp.mandate.applications_per_shortlist.toFixed(2)} label="mandate: only what fits your rules" tone="accent" />
          </div>
          <p className="text-sm text-muted">
            Applications per person: {sp.spray.applications_per_user.toFixed(2)} vs {sp.mandate.applications_per_user.toFixed(2)}. Chance an application is shortlisted: {pct(sp.spray.shortlist_rate_per_application)} vs{" "}
            {pct(sp.mandate.shortlist_rate_per_application)}.
          </p>
        </MetricCard>

        <MetricCard
          title="Credential verification time"
          label={v.label}
          n={String(v.n)}
          method={v.method}
          labelText={L[v.label]}
          caveat="timed on the machine that ran the eval, so it varies run to run and by hardware. It covers the check only, not a network round trip."
        >
          <div className="flex flex-wrap gap-8">
            <Big value={`${v.median_ms} ms`} label="median, one credential" />
            <Big value={`${v.p95_ms} ms`} label="95th percentile" />
          </div>
          <p className="text-sm text-muted">
            Checking a whole ledger of {v.full_chain_entries.toLocaleString()} entries takes {v.full_chain_check_ms} ms. A tampered credential was {v.tampered_credential_rejected ? "rejected" : "NOT rejected"}.
          </p>
        </MetricCard>

        <MetricCard
          title="Cost of a tailored application"
          label={c.label}
          n={String(c.n)}
          method={c.method}
          labelText={L[c.label]}
          caveat={
            live
              ? "real model calls, priced at the configured rate."
              : "an estimate from token counts. No model was called for this run, so it is not a live price. A live run is started from the command line, not from this page."
          }
        >
          <div className="flex flex-wrap gap-8">
            <Big value={`Rs ${tailored.inr}`} label={`per tailored application (${c.mode}, about ${Math.round(tailored.tokens_mean)} tokens)`} />
            <Big value={`Rs ${c.per_ranked_pool.inr}`} label={`per ranked pool of ${c.per_ranked_pool.applicants} applicants`} />
          </div>
          {c.error && <p className="text-sm font-semibold text-danger">Error: {c.error}</p>}
        </MetricCard>

        <MetricCard
          title="Injection detector on resume PDFs"
          label={g.label}
          n={`${g.planted_pdfs.n} planted PDFs`}
          method={g.method}
          labelText={L[g.label]}
          caveat={
            ds.skipped || !ds.all
              ? "the public benchmark (deepset prompt-injections) was not run here because its data file is not present, so only our own planted set is reported."
              : "the planted set is our own, so it is easy for the detector. The public benchmark result is shown below it."
          }
        >
          <div className="flex flex-wrap gap-8">
            <Big value={pct(g.planted_pdfs.recall, 0)} label={`recall (${g.planted_pdfs.tp} of ${g.planted_pdfs.tp + g.planted_pdfs.fn} planted found)`} />
            <Big value={pct(g.planted_pdfs.precision, 0)} label={`precision (${g.planted_pdfs.fp} clean files flagged)`} />
          </div>
          {ds.all ? (
            <p className="text-sm text-muted">
              Public benchmark: recall {pct(ds.all.recall)}, false positive rate {pct(ds.all.fpr)}.
            </p>
          ) : (
            <p className="text-sm font-semibold text-warn">Public benchmark: not run.</p>
          )}
        </MetricCard>

        <MetricCard
          title="Name-blind ranking"
          label={ns.label}
          n={`${ns.n} applicants`}
          method={ns.method}
          labelText={L[ns.label]}
          caveat="this checks that swapping names does not move anyone in our blinded ranking. It does not prove the rubric itself is fair."
        >
          <div className="flex flex-wrap gap-8">
            <Big value={ns.blind_max_rank_delta} label={`largest rank change, blinded (${ns.blind_applicants_moved} moved)`} tone="accent" />
            <Big value={ns.naive_max_rank_delta} label={`largest rank change, name visible (${ns.naive_applicants_moved} moved)`} tone="warn" />
          </div>
        </MetricCard>
      </div>
    </section>
  );
}
