import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, BadgeCheck, Info, Link2, ShieldCheck, Users } from "lucide-react";
import { api, ApiError, type CoachReport, type Estimate, type Recourse, type Simulation } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, Empty, ErrorBox, PageHeader, RangeBar, SectionTitle, Spinner } from "../../components/ui";

const MET = {
  yes: { label: "Met", tone: "accent" as const },
  partial: { label: "Partly met", tone: "warn" as const },
  no: { label: "Missing", tone: "danger" as const },
};
const SRC: Record<string, string> = { verified_credential: "Verified credential", document: "Document", self_claim: "Self-claimed" };

export default function Coach() {
  const { id = "" } = useParams();
  const { epoch } = useSession();
  const rep = useAsync(() => api.coach(id), [id, epoch]);

  if (rep.error) {
    const e = rep.error as ApiError;
    return (
      <>
        <Back />
        {e.code === "coach_after_outcome" ? (
          <Empty title="The coach opens after a decision">The poster has not made a decision on this application yet. Once they do, you will see your gaps here.</Empty>
        ) : (
          <ErrorBox error={rep.error} onRetry={rep.reload} />
        )}
      </>
    );
  }
  if (!rep.data) return <Spinner label="Re-running the ranker on your application" />;
  const r = rep.data;
  if (!r.available) {
    return (
      <>
        <Back />
        <Empty title="Nothing to compare against">{r.reason}</Empty>
      </>
    );
  }
  return <Report appId={id} r={r} />;
}

function Back() {
  return (
    <Link to="/applications" className="mb-6 inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline">
      <ArrowLeft className="size-4" /> All applications
    </Link>
  );
}

function Report({ appId, r }: { appId: string; r: CoachReport }) {
  const [sim, setSim] = useState<{ fact: Recourse | null; res: Simulation } | null>(null);
  const cells = new Map(r.winning_profile.cells.map((c) => [c.criterion_id, c.text]));

  return (
    <>
      <Back />
      <PageHeader title="Why not selected?" lead="Your gaps against what the poster asked for, what the people who were shortlisted had, and the cheapest changes that would help. Nothing here is a judgement of you." />
      <div className="mb-8 flex items-start gap-3 rounded-xl border border-info/25 bg-info-soft p-4 text-info">
        <Info className="mt-0.5 size-5 shrink-0" />
        <p className="text-sm font-semibold">
          Estimate, not a guarantee. These numbers come from the same ranker the poster used, re-run on a copy of your application, and each one is shown with a range.
        </p>
      </div>

      <div className="space-y-10">
        {/* where you stand */}
        <section>
          <SectionTitle>Where you stand</SectionTitle>
          <Card className="grid gap-8 p-8 md:grid-cols-[auto_1fr] md:items-center">
            <div>
              <div className="text-7xl font-extrabold tabular-nums tracking-tight">{sim ? sim.res.after.qualifying_pct.toFixed(0) : r.current.qualifying_pct.toFixed(0)}%</div>
              <div className="mt-1 font-semibold text-muted">estimated chance of being shortlisted</div>
            </div>
            <div>
              <RangeBar value={sim ? sim.res.after.qualifying_pct : r.current.qualifying_pct} lo={sim ? sim.res.after.ci[0] : r.current.ci[0]} hi={sim ? sim.res.after.ci[1] : r.current.ci[1]} />
              <div className="mt-2 flex justify-between text-sm text-muted">
                <span>0%</span>
                <span>
                  Likely range {(sim ? sim.res.after : r.current).ci[0].toFixed(0)}% to {(sim ? sim.res.after : r.current).ci[1].toFixed(0)}%
                </span>
                <span>100%</span>
              </div>
            </div>
          </Card>
        </section>

        {/* own gaps */}
        <section>
          <SectionTitle>Your gaps, criterion by criterion</SectionTitle>
          <Card className="divide-y divide-line">
            {r.current.evidence.map((e) => {
              const m = MET[e.met];
              const unverified = r.current.gaps.includes(`unverified:${e.criterion_id}`);
              return (
                <div key={e.criterion_id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-6 py-4">
                  <div className="min-w-0 flex-1">
                    <p className="font-bold">{cells.get(e.criterion_id) ?? e.criterion_id}</p>
                    <p className="mt-0.5 text-sm text-muted">
                      {e.quote ? (
                        <>
                          Evidence: <span className="italic">&ldquo;{e.quote}&rdquo;</span> ({SRC[e.source ?? ""] ?? e.source})
                        </>
                      ) : (
                        "No evidence found on your application"
                      )}
                    </p>
                  </div>
                  {unverified && e.met !== "no" && <Badge tone="warn">needs verified proof</Badge>}
                  <Badge tone={m.tone}>{m.label}</Badge>
                </div>
              );
            })}
          </Card>
          {r.not_scored.length > 0 && (
            <p className="mt-3 flex items-start gap-2 text-sm text-muted">
              <ShieldCheck className="mt-0.5 size-4 shrink-0 text-accent" />
              <span>
                Not scored, by design: <b className="text-ink">{r.not_scored.join(", ")}</b>. Your college and background played no part.
              </span>
            </p>
          )}
        </section>

        {/* winning profile */}
        <section>
          <SectionTitle>What shortlisted applicants had</SectionTitle>
          <KGate p={r.winning_profile} />
          <Card className="mt-3 divide-y divide-line">
            {r.winning_profile.cells.map((c) => (
              <div key={c.criterion_id} className="flex items-center gap-6 px-6 py-4">
                <p className="min-w-0 flex-1 font-semibold">{c.text}</p>
                {r.winning_profile.mode === "aggregate" ? (
                  <div className="flex w-64 items-center gap-3">
                    <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-paper ring-1 ring-inset ring-line">
                      <div className="h-full origin-left rounded-full bg-accent" style={{ width: `${(c.share_with_evidence ?? 0) * 100}%`, animation: "grow 0.8s ease-out" }} />
                    </div>
                    <span className="w-12 text-right text-sm font-bold tabular-nums">{Math.round((c.share_with_evidence ?? 0) * 100)}%</span>
                  </div>
                ) : (
                  <Badge tone={c.typical === "verified" ? "accent" : "neutral"}>{c.typical === "verified" ? "verified evidence expected" : "helpful"}</Badge>
                )}
              </div>
            ))}
          </Card>
        </section>

        {/* recourse */}
        <section>
          <SectionTitle>Cheapest changes that would help</SectionTitle>
          {r.recourse.length === 0 ? (
            <Empty title="No cheap fix found">Nothing you already own would move the estimate. See the advice below for what evidence would count.</Empty>
          ) : (
            <div className="space-y-4">
              {r.recourse.map((rc) => (
                <RecourseCard key={rc.fact_id} appId={appId} rc={rc} current={r.current} sim={sim?.fact?.fact_id === rc.fact_id ? sim.res : null} onSim={(res) => setSim({ fact: rc, res })} />
              ))}
            </div>
          )}
          <KeywordTry appId={appId} current={r.current} />
          {r.advice.length > 0 && (
            <ul className="mt-6 space-y-2 text-muted">
              {r.advice.map((a) => (
                <li key={a} className="flex gap-2">
                  <ArrowRight className="mt-1 size-4 shrink-0 text-accent" /> {a}
                </li>
              ))}
            </ul>
          )}
        </section>
        <p className="border-t border-line pt-4 text-sm text-faint">{r.note}</p>
      </div>
    </>
  );
}

function KGate({ p }: { p: CoachReport["winning_profile"] }) {
  const agg = p.mode === "aggregate";
  return (
    <div className={cx("flex items-start gap-3 rounded-xl border p-4", agg ? "border-accent/25 bg-accent-soft text-accent-dark" : "border-warn/30 bg-warn-soft text-warn")}>
      <Users className="mt-0.5 size-5 shrink-0" />
      <div className="text-sm">
        <p className="font-extrabold">
          {agg ? `Group view of ${p.k} shortlisted people` : "Example profile built from the rubric"}
        </p>
        <p className="mt-0.5 font-medium">
          {agg
            ? `${p.k} people were shortlisted, at least the ${p.k_min} we require. You see group-level shares only, never one person's profile.`
            : `Only ${p.k} ${p.k === 1 ? "person was" : "people were"} shortlisted, fewer than the ${p.k_min} we require to protect them. So this is built from the poster's rubric, not from any real applicant.`}
        </p>
      </div>
    </div>
  );
}

function useCountUp(to: number, from: number, run: boolean, ms = 1400) {
  const [v, setV] = useState(from);
  const raf = useRef(0);
  useEffect(() => {
    if (!run) return setV(from);
    const t0 = performance.now();
    const tick = (t: number) => {
      const k = Math.min((t - t0) / ms, 1);
      setV(from + (to - from) * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [to, from, run, ms]);
  return v;
}

function RecourseCard({ appId, rc, current, sim, onSim }: { appId: string; rc: Recourse; current: Estimate; sim: Simulation | null; onSim: (s: Simulation) => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const verified = rc.source === "verified_credential";
  const before = sim?.before.qualifying_pct ?? current.qualifying_pct;
  const after = sim?.after.qualifying_pct ?? before;
  const shown = useCountUp(after, before, !!sim);

  async function link() {
    setBusy(true);
    setErr(null);
    try {
      onSim(await api.simulate(appId, [rc.fact_id]));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className={cx("p-6 transition-shadow", sim && "shadow-lg ring-2 ring-accent/30")}>
      <div className="flex flex-wrap items-start gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {verified ? (
              <Badge tone="accent">
                <BadgeCheck className="size-3.5" /> Verified credential
              </Badge>
            ) : (
              <Badge tone="warn">{SRC[rc.source]}</Badge>
            )}
            <Badge>{rc.cost}</Badge>
          </div>
          <p className="mt-2 text-lg font-bold leading-snug">{rc.fact}</p>
          <p className="mt-1 text-sm text-muted">
            Predicted: {before.toFixed(0)}% &rarr; {rc.qualifying_pct_after.toFixed(0)}% ({rc.ci_after[0].toFixed(0)}% to {rc.ci_after[1].toFixed(0)}% likely), +{rc.lift.toFixed(0)} points
          </p>
        </div>
        {!sim && (
          <Button size="lg" onClick={link} busy={busy}>
            <Link2 className="size-5" /> {verified ? "Link this verified credential" : "Try adding this claim"}
          </Button>
        )}
      </div>
      {err && <p className="mt-3 text-sm text-danger">{err}</p>}
      {sim && (
        <div className="rise mt-6 grid gap-8 border-t border-line pt-6 md:grid-cols-[auto_1fr] md:items-center">
          <div className="flex items-center gap-5">
            <div className="text-center">
              <div className="text-3xl font-extrabold tabular-nums text-faint line-through decoration-2">{before.toFixed(0)}%</div>
              <div className="text-xs font-semibold uppercase tracking-wider text-faint">before</div>
            </div>
            <ArrowRight className="size-7 text-accent" />
            <div className="text-center">
              <div className="text-7xl font-extrabold tabular-nums tracking-tight text-accent">{shown.toFixed(0)}%</div>
              <div className="text-xs font-semibold uppercase tracking-wider text-accent">after</div>
            </div>
          </div>
          <div>
            <RangeBar value={shown} lo={sim.after.ci[0]} hi={sim.after.ci[1]} />
            <p className="mt-2 text-sm text-muted">
              Likely range <b className="text-ink">{sim.after.ci[0].toFixed(0)}% to {sim.after.ci[1].toFixed(0)}%</b>. The ranker was re-run live on a copy of your application: <b className="text-ink">+{sim.lift.toFixed(1)} points</b>. An estimate, not a guarantee. Nothing was changed on your real application.
            </p>
          </div>
        </div>
      )}
    </Card>
  );
}

/** The honesty check: unverified keywords should barely move the estimate. */
function KeywordTry({ appId, current }: { appId: string; current: Estimate }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<Simulation | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function tryIt() {
    if (!text.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      const fact = await api.addFact("skill", text.trim());
      setRes(await api.simulate(appId, [fact.id]));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="mt-4 bg-paper/60 p-6">
      <h3 className="font-extrabold">Try adding keywords instead</h3>
      <p className="mt-0.5 text-sm text-muted">Type skills you have not proven. The ranker looks for evidence, not for words, so unverified claims count for very little.</p>
      <div className="mt-3 flex flex-wrap gap-3">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. Photoshop, Illustrator, portfolio, social media expert"
          className="min-w-64 flex-1 rounded-lg border border-line-strong bg-surface px-3 py-2.5 focus:border-accent focus:outline-none"
        />
        <Button variant="secondary" onClick={tryIt} busy={busy}>
          See what it does
        </Button>
      </div>
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
      {res && (
        <p className="rise mt-3 font-semibold">
          {current.qualifying_pct.toFixed(0)}% &rarr; {res.after.qualifying_pct.toFixed(0)}% ({res.lift >= 0 ? "+" : ""}
          {res.lift.toFixed(1)} points). <span className="font-normal text-muted">Inside the noise of the range, and far below what one verified credential does.</span>
        </p>
      )}
    </Card>
  );
}
