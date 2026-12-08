import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, ChevronDown, ExternalLink, Gavel, ListChecks, Play, Wrench, Target } from "lucide-react";
import { api, ApiError, type AgentRun, type AgentStep, type Digest, type Pick } from "../../lib/api";
import { useSession } from "../../lib/session";
import { reasonText } from "../../lib/format";
import { Badge, Button, Card, cx, Empty, ErrorBox, PageHeader, SectionTitle, Spinner, Stat } from "../../components/ui";

const runKey = (sub: string) => `lastRun:${sub}`;

export default function AgentPage() {
  const { persona, epoch } = useSession();
  const [run, setRun] = useState<AgentRun | null>(null);
  const [live, setLive] = useState<Digest | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingPrev, setLoadingPrev] = useState(true);
  const [err, setErr] = useState<Error | null>(null);

  // reopen the last run so the digest survives a page change
  useEffect(() => {
    setRun(null);
    setLive(null);
    setErr(null);
    const id = localStorage.getItem(runKey(persona.sub));
    if (!id) return setLoadingPrev(false);
    api
      .agentRun(id)
      .then((r) => {
        setRun(r);
        setLive(r.digest);
      })
      .catch(() => localStorage.removeItem(runKey(persona.sub)))
      .finally(() => setLoadingPrev(false));
  }, [epoch, persona.sub]);

  async function go() {
    setBusy(true);
    setErr(null);
    try {
      const d = await api.runAgent();
      localStorage.setItem(runKey(persona.sub), d.run_id);
      setLive(d);
      setRun(await api.agentRun(d.run_id));
    } catch (e) {
      setErr(e instanceof ApiError && e.status === 409 ? new Error("Set a mandate first: the agent only acts inside the rules you give it.") : (e as Error));
    } finally {
      setBusy(false);
    }
  }

  const d = live;
  return (
    <>
      <PageHeader
        title="My agent"
        lead="It searches every rung you are allowed on, picks the best few inside your rules and your daily budget, and tells you what it skipped and why."
        actions={
          <Button size="lg" onClick={go} busy={busy}>
            <Play className="size-5" /> Run my agent
          </Button>
        }
      />
      {err && <ErrorBox error={err} />}
      {loadingPrev ? (
        <Spinner />
      ) : !d ? (
        <Empty title="No run yet">
          Press <b>Run my agent</b>. It uses your <Link to="/mandate" className="font-semibold text-accent underline">mandate</Link>: the types you want, a minimum fit and your caps.
        </Empty>
      ) : (
        <div className="rise space-y-8">
          <Card className="p-8">
            <p className="mb-6 text-xl font-semibold">
              {d.applied.length} applied, {d.needs_approval.length} need your approval, {d.skipped.length} skipped.
            </p>
            <div className="grid grid-cols-2 gap-8 md:grid-cols-4">
              <Stat value={d.applied.length} label="Applied" tone="accent" />
              <Stat value={d.needs_approval.length} label="Need your approval" tone="warn" />
              <Stat value={d.skipped.length} label="Skipped, with reasons" />
              <Stat value={d.ready_pack.length} label="Ready to submit yourself" />
            </div>
            <p className="mt-6 border-t border-line pt-4 text-sm text-muted">
              {d.estimates_note}. Policy {d.policy_version}, mandate version {d.mandate_version}.
            </p>
          </Card>

          <PickList title="Applied for you" picks={d.applied} tone="accent" empty="Nothing new was applied. Your daily cap may already be used: that is the cap working." />
          {d.needs_approval.length > 0 && <PickList title="Needs your approval" picks={d.needs_approval} tone="warn" approvable />}
          <PickList title="Skipped, and why" picks={d.skipped} tone="neutral" empty="Nothing was skipped." collapsible />
          <PickList title="Ready to submit yourself" picks={d.ready_pack} tone="info" external collapsible hint="These take applications on their own site. The agent prepares a pack; a human submits." />

          {run && <XRay run={run} />}
        </div>
      )}
    </>
  );
}

function PickList({
  title,
  picks,
  tone,
  empty,
  approvable,
  external,
  collapsible,
  hint,
}: {
  title: string;
  picks: Pick[];
  tone: "accent" | "warn" | "neutral" | "info";
  empty?: string;
  approvable?: boolean;
  external?: boolean;
  collapsible?: boolean;
  hint?: string;
}) {
  const [open, setOpen] = useState(!collapsible || title.startsWith("Skipped"));
  const shown = open ? picks : [];
  return (
    <div>
      <SectionTitle
        aside={
          collapsible &&
          picks.length > 0 && (
            <button onClick={() => setOpen((o) => !o)} className="flex cursor-pointer items-center gap-1 text-sm font-semibold text-accent">
              {open ? "Hide" : `Show all ${picks.length}`} <ChevronDown className={cx("size-4 transition-transform", open && "rotate-180")} />
            </button>
          )
        }
      >
        {title} ({picks.length})
      </SectionTitle>
      {hint && <p className="-mt-1 mb-3 text-sm text-muted">{hint}</p>}
      {picks.length === 0 ? (
        empty && <p className="rounded-xl border border-dashed border-line-strong px-4 py-5 text-muted">{empty}</p>
      ) : (
        shown.length > 0 && (
          <Card className="divide-y divide-line">
            {shown.map((p) => (
              <PickRow key={p.opportunity_id} p={p} tone={tone} approvable={approvable} external={external} />
            ))}
          </Card>
        )
      )}
    </div>
  );
}

function PickRow({ p, tone, approvable, external }: { p: Pick; tone: "accent" | "warn" | "neutral" | "info"; approvable?: boolean; external?: boolean }) {
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4">
      <div className="min-w-0 flex-1">
        <p className="truncate font-bold">{p.title}</p>
        <p className="mt-0.5 text-sm text-muted">{reasonText(p.reason)}</p>
      </div>
      <div className="flex items-center gap-5 text-sm">
        <span title="How well your skills match" className="text-muted">
          Fit <b className="text-ink">{Math.round(p.fit * 100)}%</b>
        </span>
        <span title="Expected value: chance of a response times what it is worth" className="text-muted">
          EV <b className="text-ink">{p.ev.toFixed(2)}</b>
        </span>
        <Badge tone={tone}>{p.reason === "ok" ? "applied" : p.reason.startsWith("cap_") ? "cap" : p.reason === "duplicate" ? "duplicate" : p.reason === "age_18_plus" ? "18+" : external ? "yours to submit" : approvable ? "needs approval" : "skipped"}</Badge>
      </div>
      {approvable &&
        (done ? (
          <Badge tone="accent">Applied</Badge>
        ) : (
          <Button
            size="sm"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api.apply(p.opportunity_id);
                setDone(true);
              } finally {
                setBusy(false);
              }
            }}
          >
            Approve
          </Button>
        ))}
      {external && p.apply_url && (
        <a href={p.apply_url} target="_blank" rel="noreferrer" className="text-accent" aria-label="Open original posting">
          <ExternalLink className="size-4" />
        </a>
      )}
    </div>
  );
}

/* ---------------- Agent X-ray ---------------- */

const KIND = {
  plan: { icon: Target, label: "Plan", tone: "info" as const },
  tool: { icon: Wrench, label: "Tool call", tone: "neutral" as const },
  policy: { icon: Gavel, label: "Policy check", tone: "accent" as const },
  output: { icon: ListChecks, label: "Output", tone: "accent" as const },
};

function XRay({ run }: { run: AgentRun }) {
  const [open, setOpen] = useState(false);
  const titles = new Map<string, string>();
  [...run.digest.applied, ...run.digest.skipped, ...run.digest.needs_approval, ...run.digest.ready_pack].forEach((p) => titles.set(p.opportunity_id, p.title));
  const policy = run.steps.filter((s) => s.kind === "policy");
  const other = run.steps.filter((s) => s.kind !== "policy" && s.kind !== "output");
  const outputs = run.steps.filter((s) => s.kind === "output");
  const tIn = sum(run.steps, "tokens_in"),
    tOut = sum(run.steps, "tokens_out"),
    cost = sum(run.steps, "cost_inr"),
    lat = sum(run.steps, "latency_ms");
  const byAction = policy.reduce<Record<string, number>>((m, s) => ((m[String(s.detail.action)] = (m[String(s.detail.action)] ?? 0) + 1), m), {});

  return (
    <div>
      <SectionTitle aside={<span className="text-sm text-muted">{run.steps.length} steps</span>}>
        <span className="inline-flex items-center gap-1.5">
          <Activity className="size-4" /> Agent X-ray
        </span>
      </SectionTitle>
      <Card className="p-6">
        <div className="mb-5 flex flex-wrap gap-x-8 gap-y-2 text-sm text-muted">
          <span>
            Tokens <b className="text-ink">{tIn + tOut ? `${tIn} in, ${tOut} out` : "none"}</b>
          </span>
          <span>
            Latency <b className="text-ink">{lat ? `${lat} ms` : "not timed"}</b>
          </span>
          <span>
            Cost <b className="text-ink">{"₹"}{cost.toFixed(2)}</b>
          </span>
          {!tIn && !tOut && <span className="text-faint">No model call was needed: these decisions come from the deterministic policy engine.</span>}
        </div>
        <ol className="relative space-y-3 border-l-2 border-line pl-6">
          {other.map((s) => (
            <StepRow key={s.seq} s={s} />
          ))}
          <li className="relative">
            <span className="absolute -left-[33px] top-1 grid size-5 place-items-center rounded-full bg-accent-soft ring-4 ring-surface">
              <Gavel className="size-3 text-accent" />
            </span>
            <button onClick={() => setOpen((o) => !o)} className="flex w-full cursor-pointer items-center justify-between rounded-lg bg-paper px-4 py-3 text-left">
              <span>
                <span className="font-bold">Policy checks, one per candidate ({policy.length})</span>
                <span className="ml-3 text-sm text-muted">{Object.entries(byAction).map(([a, n]) => `${n} ${a.replace("_", " ")}`).join(", ")}</span>
              </span>
              <ChevronDown className={cx("size-5 text-muted transition-transform", open && "rotate-180")} />
            </button>
            {open && (
              <div className="mt-2 max-h-96 overflow-auto rounded-lg border border-line">
                <table className="w-full text-sm">
                  <thead className="sticky top-0 bg-paper text-left text-xs uppercase tracking-wider text-muted">
                    <tr>
                      <th className="px-3 py-2">#</th>
                      <th className="px-3 py-2">Posting</th>
                      <th className="px-3 py-2">Decision</th>
                      <th className="px-3 py-2">Reason</th>
                      <th className="px-3 py-2 text-right">Fit</th>
                      <th className="px-3 py-2 text-right">EV</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {policy.map((s) => (
                      <tr key={s.seq}>
                        <td className="px-3 py-2 text-faint">{s.seq}</td>
                        <td className="max-w-64 truncate px-3 py-2 font-semibold">{titles.get(s.name) ?? s.name}</td>
                        <td className="px-3 py-2">
                          <Badge tone={s.detail.action === "apply" ? "accent" : s.detail.action === "skip" ? "neutral" : "info"}>{String(s.detail.action).replace("_", " ")}</Badge>
                        </td>
                        <td className="px-3 py-2 text-muted">{reasonText(String(s.detail.reason))}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{Math.round(Number(s.detail.fit) * 100)}%</td>
                        <td className="px-3 py-2 text-right tabular-nums">{Number(s.detail.ev).toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </li>
          {outputs.map((s) => (
            <StepRow key={s.seq} s={s} />
          ))}
        </ol>
      </Card>
    </div>
  );
}

const sum = (steps: AgentStep[], k: "tokens_in" | "tokens_out" | "cost_inr" | "latency_ms") => steps.reduce((a, s) => a + (s[k] ?? 0), 0);

function StepRow({ s }: { s: AgentStep }) {
  const k = KIND[s.kind as keyof typeof KIND] ?? KIND.tool;
  const Icon = k.icon;
  return (
    <li className="relative">
      <span className="absolute -left-[33px] top-1 grid size-5 place-items-center rounded-full bg-accent-soft ring-4 ring-surface">
        <Icon className="size-3 text-accent" />
      </span>
      <div className="flex items-center gap-2">
        <Badge tone={k.tone}>{k.label}</Badge>
        <span className="font-bold">{s.name}</span>
        <span className="text-xs text-faint">step {s.seq}</span>
      </div>
      <dl className="mt-1.5 grid gap-x-6 gap-y-0.5 text-sm text-muted md:grid-cols-2">
        {Object.entries(s.detail).map(([key, v]) => (
          <div key={key} className="flex gap-2">
            <dt className="shrink-0 font-semibold text-ink">{key.replace(/_/g, " ")}</dt>
            <dd className="min-w-0 break-words">{Array.isArray(v) ? (v.length > 3 ? `${v.slice(0, 3).join(", ")} and ${v.length - 3} more` : v.join(", ")) : v && typeof v === "object" ? Object.entries(v).map(([a, b]) => `${a} ${String(b)}`).join(", ") : String(v)}</dd>
          </div>
        ))}
      </dl>
    </li>
  );
}
