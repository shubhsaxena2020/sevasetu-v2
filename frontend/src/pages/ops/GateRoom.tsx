import { useEffect, useRef, useState } from "react";
import { Ban, CheckCircle2, FlaskConical, Lock, ShieldCheck, XCircle } from "lucide-react";
import { api, ApiError, type GateModel, type GateRun, type Prereg } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";

const GATE_NAME: Record<string, string> = {
  ndcg_lift: "NDCG@10 lift over the baseline",
  ope_agrees: "Offline estimate shows a gain",
  exposure_parity: "Exposure parity (fairness gate)",
};
const SEED_SECONDS = 3.7; // observed: 10 seeds take about 37 s
const f2 = (n: number) => n.toFixed(2);
const f3 = (n: number) => n.toFixed(3);

async function loadLatest(): Promise<GateRun | null> {
  try {
    return await api.gateLatest();
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export default function GateRoom() {
  const { epoch } = useSession();
  const pre = useAsync(() => api.gatePrereg(), [epoch]);
  const latest = useAsync(loadLatest, [epoch]);
  const [run, setRun] = useState<GateRun | null>(null);
  const shown = run ?? latest.data;

  return (
    <div className="relative">
      <Watermark />
      <div className="mb-6 flex items-center gap-3 rounded-xl border-2 border-warn/50 bg-warn-soft px-5 py-3 text-warn">
        <FlaskConical className="size-6 shrink-0" />
        <p className="font-extrabold uppercase tracking-wide">Simulated</p>
        <p className="text-sm font-semibold">Everything on this page comes from SevaSim, a seeded simulator with synthetic users. It shows the gate works. It is not a claim about real-world lift.</p>
      </div>
      <PageHeader title="Gate Room" lead="A new model goes live only if it passes the offline evaluation, the fairness gate and a human. The thresholds below were fixed before any run." />

      <section className="mb-10">
        <SectionTitle>Pre-registered thresholds</SectionTitle>
        {pre.error ? <ErrorBox error={pre.error} onRetry={pre.reload} /> : !pre.data ? <Spinner /> : <PreregCards p={pre.data.preregistered} />}
      </section>

      <RunPanel
        seeds={10}
        onDone={(r) => {
          setRun(r);
        }}
      />

      {latest.error ? (
        <ErrorBox error={latest.error} onRetry={latest.reload} />
      ) : latest.loading && !shown ? (
        <Spinner />
      ) : shown ? (
        <Results key={shown.run_id} run={shown} />
      ) : (
        <Card className="p-8 text-center text-muted">No run yet. Press Run evaluation.</Card>
      )}
    </div>
  );
}

function Watermark() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-40 grid select-none place-items-center overflow-hidden">
      <span className="-rotate-[24deg] text-[9rem] font-black uppercase tracking-widest text-warn/[0.07]">Simulated</span>
    </div>
  );
}

function PreregCards({ p }: { p: Prereg }) {
  const items = [
    { k: `NDCG@${p.ndcg_k}`, v: `at least +${(p.ndcg_lift_min * 100).toFixed(0)}%`, d: "ranking quality lift over the frozen baseline" },
    { k: "Exposure parity", v: `at least ${p.exposure_parity_min.toFixed(1)}`, d: "rural vs urban share of exposure, so no group is quietly buried" },
    { k: "Offline estimate", v: `lift above ${p.ope_dr_lift_min.toFixed(0)}`, d: `doubly robust estimate, ${(p.alpha_ci * 100).toFixed(0)}% interval` },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {items.map((i) => (
        <Card key={i.k} className="p-5">
          <p className="flex items-center gap-2 text-sm font-bold text-muted">
            <Lock className="size-4" /> {i.k}
          </p>
          <p className="mt-1 text-2xl font-extrabold">{i.v}</p>
          <p className="mt-1 text-sm text-muted">{i.d}</p>
        </Card>
      ))}
    </div>
  );
}

/* ---------------- run with real progress state ---------------- */

function RunPanel({ seeds, onDone }: { seeds: number; onDone: (r: GateRun) => void }) {
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [err, setErr] = useState<Error | null>(null);
  const t0 = useRef(0);
  const est = seeds * SEED_SECONDS;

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
      onDone(await api.gateRun(seeds));
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };

  const step = Math.min(seeds, Math.floor(elapsed / SEED_SECONDS) + 1);
  const pct = Math.min(96, (elapsed / est) * 100);
  return (
    <section className="mb-10">
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-lg font-bold">Run the evaluation</h3>
            <p className="text-sm text-muted">
              Trains candidates A and B on {seeds} simulator seeds and judges both against the frozen baseline. Takes about {Math.round(est)} seconds.
            </p>
          </div>
          <Button size="lg" onClick={go} busy={busy}>
            {busy ? "Running" : "Run evaluation"}
          </Button>
        </div>
        {busy && (
          <div className="mt-5" role="status">
            <div className="h-3 overflow-hidden rounded-full bg-paper ring-1 ring-inset ring-line">
              <div className="h-full rounded-full bg-accent transition-all duration-200" style={{ width: `${pct}%` }} />
            </div>
            <p className="mt-2 text-sm font-semibold text-muted">
              Seed {step} of {seeds}: simulate users, train LambdaRank, score off-policy estimates. {elapsed.toFixed(0)} s elapsed. Progress is estimated; the server reports only when it is done.
            </p>
          </div>
        )}
        {err && <div className="mt-4"><ErrorBox error={err} /></div>}
      </Card>
    </section>
  );
}

/* ---------------- results ---------------- */

function Results({ run }: { run: GateRun }) {
  const [models, setModels] = useState<GateModel[]>(run.models);
  const [reply, setReply] = useState<Record<string, { ok: boolean; text: string }>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const b = run.run.baseline;
  const pre = run.run.preregistered;

  const approve = async (m: GateModel) => {
    setBusy(m.id);
    try {
      const r = await api.gateApprove(m.id);
      setModels((all) => all.map((x) => (x.id === m.id ? { ...x, ...r.model } : x.status === "live" ? { ...x, status: "shadow" } : x)));
      setReply((x) => ({ ...x, [m.id]: { ok: true, text: "Approved by a human. Recorded in the audit ledger." } }));
    } catch (e) {
      const err = e as ApiError;
      const d = err.detail as { failed_gates?: string[]; message?: string } | undefined;
      const names = (d?.failed_gates ?? []).map((g) => GATE_NAME[g] ?? g).join(", ");
      setReply((x) => ({ ...x, [m.id]: { ok: false, text: `Refused (HTTP ${err.status}): ${(d?.message ?? err.message).replace(/\.?$/, ".")}${names ? ` Failed gate: ${names}.` : ""}` } }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <section className="mb-10">
        <SectionTitle aside={<span className="text-sm text-faint">{run.run.seeds.length} seeds, {run.run.seconds.toFixed(0)} s, run {run.run_id}</span>}>Baseline vs candidates</SectionTitle>
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[40rem] text-left">
            <thead>
              <tr className="border-b border-line text-sm text-muted">
                <th className="px-6 py-3 font-bold"></th>
                <th className="px-4 py-3 font-bold">Baseline</th>
                {models.map((m) => (
                  <th key={m.id} className="px-4 py-3 font-bold">Candidate {m.candidate}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              <tr>
                <td className="px-6 py-4 font-bold">NDCG@{pre.ndcg_k}</td>
                <td className="px-4 py-4 tabular-nums">{f3(b.ndcg_at_10)}</td>
                {models.map((m) => (
                  <td key={m.id} className="px-4 py-4 tabular-nums">
                    <span className="font-bold">{f3(m.report.ndcg_at_10)}</span>
                    <span className="block text-sm text-muted">
                      lift {(m.report.ndcg_lift.mean * 100).toFixed(1)}% ({(m.report.ndcg_lift.ci[0] * 100).toFixed(1)}% to {(m.report.ndcg_lift.ci[1] * 100).toFixed(1)}%)
                    </span>
                  </td>
                ))}
              </tr>
              <tr>
                <td className="px-6 py-4 font-bold">Exposure parity</td>
                <td className="px-4 py-4 tabular-nums">{f2(b.exposure_parity)}</td>
                {models.map((m) => (
                  <td key={m.id} className="px-4 py-4 tabular-nums">
                    <span className={cx("font-bold", m.report.gates.exposure_parity?.passed ? "text-accent" : "text-danger")}>{f2(m.report.exposure_parity.mean)}</span>
                    <span className="block text-sm text-muted">
                      {Object.entries(m.report.exposure_parity.by_group).map(([g, v]) => `${g} ${f2(v)}`).join(" / ")}
                    </span>
                  </td>
                ))}
              </tr>
              <tr>
                <td className="px-6 py-4 font-bold">Simulator truth</td>
                <td className="px-4 py-4 tabular-nums">{f2(b.mean_true_value)}</td>
                {models.map((m) => (
                  <td key={m.id} className="px-4 py-4 tabular-nums">{f2(m.report.ope.mean_true_value)}</td>
                ))}
              </tr>
            </tbody>
          </table>
        </Card>
      </section>

      <section className="mb-10">
        <SectionTitle>Offline estimate vs the simulator's truth</SectionTitle>
        <Card className="space-y-6 p-6">
          <p className="text-sm text-muted">
            The offline estimate is computed from logged data only, without running the model. In the simulator we also know the true value, so we can check the estimate honestly. The bar is the {(pre.alpha_ci * 100).toFixed(0)}% interval, the dot is the
            estimate, the line is the truth.
          </p>
          {models.map((m) => (
            <OpeRow key={m.id} m={m} />
          ))}
        </Card>
      </section>

      <section className="mb-10">
        <SectionTitle>Candidates</SectionTitle>
        <div className="grid gap-5 lg:grid-cols-2">
          {models.map((m) => (
            <CandidateCard key={m.id} m={m} busy={busy === m.id} reply={reply[m.id]} onApprove={() => approve(m)} />
          ))}
        </div>
      </section>
    </>
  );
}

function OpeRow({ m }: { m: GateModel }) {
  const o = m.report.ope;
  const lo = Math.min(o.dr.mean_ci[0], o.mean_true_value) - 0.1;
  const hi = Math.max(o.dr.mean_ci[1], o.mean_true_value) + 0.1;
  const at = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <div>
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-bold">Candidate {m.candidate}</p>
        <p className="text-sm text-muted">
          estimate {f2(o.dr.mean_estimate)}, truth {f2(o.mean_true_value)}, truth inside the interval in {o.dr.truth_inside_ci_in_seeds} seeds
        </p>
      </div>
      <div className="relative h-6 rounded-full bg-paper ring-1 ring-inset ring-line">
        <div className="absolute inset-y-1 rounded-full bg-accent/25" style={{ left: at(o.dr.mean_ci[0]), width: `calc(${at(o.dr.mean_ci[1])} - ${at(o.dr.mean_ci[0])})` }} />
        <div className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-white" style={{ left: at(o.dr.mean_estimate) }} title="estimate" />
        <div className="absolute inset-y-0 w-0.5 bg-ink" style={{ left: at(o.mean_true_value) }} title="truth" />
      </div>
    </div>
  );
}

function CandidateCard({ m, busy, reply, onApprove }: { m: GateModel; busy: boolean; reply?: { ok: boolean; text: string }; onApprove: () => void }) {
  const blocked = !m.passed;
  const live = m.status === "live";
  return (
    <Card className={cx("flex flex-col overflow-hidden", blocked && "border-danger/40")}>
      <div className={cx("flex items-center gap-3 px-6 py-4", blocked ? "bg-danger-soft text-danger" : live ? "bg-accent-soft text-accent-dark" : "bg-paper")}>
        {blocked ? <Ban className="size-6" /> : <ShieldCheck className="size-6 text-accent" />}
        <div className="min-w-0 flex-1">
          <p className="text-lg font-extrabold">Candidate {m.candidate}</p>
          <p className="text-sm font-semibold opacity-80">{m.report.description}</p>
        </div>
        {blocked ? <Badge tone="danger">BLOCKED</Badge> : live ? <Badge tone="accent">LIVE</Badge> : <Badge tone="info">passes all gates</Badge>}
      </div>
      {blocked && (
        <div className="border-b border-danger/20 bg-danger-soft/60 px-6 py-3 text-sm font-bold text-danger">
          Blocked by the {m.failed_gates.map((g) => GATE_NAME[g] ?? g).join(" and ")}. Higher accuracy does not buy an exemption.
        </div>
      )}
      <ul className="divide-y divide-line px-6">
        {Object.entries(m.report.gates).map(([k, g]) => (
          <li key={k} className="flex items-center gap-3 py-3">
            {g.passed ? <CheckCircle2 className="size-5 shrink-0 text-accent" /> : <XCircle className="size-5 shrink-0 text-danger" />}
            <span className={cx("flex-1 font-semibold", !g.passed && "text-danger")}>{GATE_NAME[k] ?? k}</span>
            <span className="text-sm text-muted tabular-nums">{gateValue(k, g.value)} vs {gateThreshold(k, g.threshold)}</span>
          </li>
        ))}
      </ul>
      <p className="px-6 pb-1 pt-3 text-xs text-faint">Features: {m.report.features}</p>
      <div className="mt-auto space-y-3 p-6 pt-3">
        {live ? (
          <p className="flex items-center gap-2 font-semibold text-accent"><CheckCircle2 className="size-5" /> Live. Approved by {m.approver ?? "a human"}.</p>
        ) : (
          <Button onClick={onApprove} busy={busy} variant={blocked ? "secondary" : "primary"} className="w-full">
            {blocked ? "Try to approve anyway" : "Approve (human)"}
          </Button>
        )}
        {reply && (
          <p className={cx("rounded-lg px-3 py-2 text-sm font-semibold", reply.ok ? "bg-accent-soft text-accent-dark" : "bg-danger-soft text-danger")} role="status">
            {reply.text}
          </p>
        )}
      </div>
    </Card>
  );
}

function gateValue(k: string, v: unknown): string {
  const o = v as { mean?: number } | number;
  const n = typeof o === "number" ? o : (o.mean ?? 0);
  return k === "ndcg_lift" ? `+${(n * 100).toFixed(1)}%` : f2(n);
}
function gateThreshold(k: string, t: number): string {
  return k === "ndcg_lift" ? `+${(t * 100).toFixed(0)}%` : k === "ope_agrees" ? `>${t}` : `${t}`;
}
