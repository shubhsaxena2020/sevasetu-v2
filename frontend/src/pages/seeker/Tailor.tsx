// Truth-gated tailoring: resume + cover note where every line is backed by named facts.
// Hover a line to light up its source facts; hover a fact to light up the lines that use it.
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowRight, CheckCircle2, ExternalLink, FileCheck2, Lightbulb, ShieldCheck, XCircle } from "lucide-react";
import { api, type Fact } from "../../lib/api";
import { apiX, type TailorLine, type TailorResult, type Violation } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { BudgetChip, SourceBadge } from "../../components/Proof";
import { Badge, Card, cx, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";

const DEFAULT_OPP = "demo-react";

export function violationText(v: Violation): string {
  switch (v.kind) {
    case "skill":
      return `Skill you do not have: ${v.token}`;
    case "number":
      return `Number not in your facts: ${v.token}`;
    case "qualifier":
      return `Inflating word: "${v.token}"`;
    case "organisation":
      return `Organisation not in your facts: ${v.token}`;
    case "date":
      return `Date not in your facts: ${v.token}`;
    default:
      return `${v.kind}: ${v.token}`;
  }
}

export default function Tailor() {
  const { oppId, id: appId } = useParams();
  const { epoch } = useSession();
  const nav = useNavigate();
  const oppIdEff = oppId ?? DEFAULT_OPP;

  const opps = useAsync(() => api.search({ limit: 50 }), [epoch]);
  const me = useAsync(() => api.me(), [epoch]);
  const res = useAsync(() => (appId ? apiX.tailorApplication(appId) : apiX.tailor(oppIdEff)), [appId, oppIdEff, epoch]);

  const options = useMemo(() => (opps.data?.items ?? []).filter((o) => o.trust.score >= 0.5 && o.eligibility?.ok !== false), [opps.data]);

  return (
    <>
      <PageHeader
        title="Tailored for this posting"
        lead="Every line below cites facts you actually have. A line that claims anything your facts do not show is thrown out before you ever see it."
        actions={
          !appId && (
            <label className="block text-sm font-semibold text-muted">
              Posting
              <select
                value={oppIdEff}
                onChange={(e) => nav(`/tailor/${encodeURIComponent(e.target.value)}`)}
                className="mt-1 block w-80 max-w-full cursor-pointer rounded-lg border border-line-strong bg-surface px-3 py-2.5 text-sm font-semibold text-ink"
              >
                {!options.some((o) => o.id === oppIdEff) && <option value={oppIdEff}>{oppIdEff}</option>}
                {options.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.title}
                  </option>
                ))}
              </select>
            </label>
          )
        }
      />
      {res.error ? (
        <ErrorBox error={res.error} onRetry={res.reload} />
      ) : !res.data || !me.data ? (
        <Spinner label="Checking every line against your facts" />
      ) : (
        <Result r={res.data} facts={me.data.facts} />
      )}
    </>
  );
}

function Result({ r, facts }: { r: TailorResult; facts: Fact[] }) {
  const [hoverLine, setHoverLine] = useState<string[] | null>(null);
  const [hoverFact, setHoverFact] = useState<string | null>(null);
  const factById = useMemo(() => new Map(facts.map((f) => [f.id, f])), [facts]);

  const litFacts = new Set(hoverLine ?? []);
  const lineLit = (l: TailorLine) => (hoverFact ? l.fact_ids.includes(hoverFact) : false);
  const anyHover = hoverLine !== null || hoverFact !== null;
  const sameLine = (l: TailorLine) => hoverLine === l.fact_ids;

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone="accent">
          <ShieldCheck className="size-3.5" /> Truth gate: {r.gate.kept} of {r.gate.checked} lines kept, {r.gate.dropped} rejected
        </Badge>
        <span className="text-sm font-semibold text-muted">for {r.opportunity_title}</span>
        <span className="ml-auto">
          <BudgetChip b={r.budget} />
        </span>
      </div>

      <div className="grid gap-8 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-8">
          <section>
            <SectionTitle aside={<span className="text-xs text-faint">Hover a line to see where it comes from</span>}>Resume</SectionTitle>
            <Card className="divide-y divide-line">
              {r.resume.bullets.map((b, i) => (
                <Line key={i} factById={factById} line={b} lit={lineLit(b) || sameLine(b)} dim={anyHover && !lineLit(b) && !sameLine(b)} onEnter={() => setHoverLine(b.fact_ids)} onLeave={() => setHoverLine(null)} />
              ))}
              {r.resume.bullets.length === 0 && <p className="p-6 text-muted">Nothing could be claimed from your current facts. Add or verify some below.</p>}
            </Card>
          </section>

          <section>
            <SectionTitle>Cover note</SectionTitle>
            <Card className="p-6">
              <p className="text-muted">{r.cover_note.greeting}</p>
              <div className="my-3 space-y-1">
                {r.cover_note.lines.map((l, i) => (
                  <p
                    key={i}
                    onMouseEnter={() => setHoverLine(l.fact_ids)}
                    onMouseLeave={() => setHoverLine(null)}
                    className={cx("-mx-2 rounded-md px-2 py-1 transition-colors", lineLit(l) || sameLine(l) ? "bg-accent-soft" : "hover:bg-paper")}
                  >
                    {l.text}
                  </p>
                ))}
              </div>
              <p className="text-muted">{r.cover_note.closing}</p>
            </Card>
          </section>

          <section>
            <SectionTitle>{r.rejected.length ? "Rejected by the truth gate" : "Rejected claims"}</SectionTitle>
            {r.rejected.length === 0 ? (
              <div className="flex items-center gap-2 rounded-xl border border-accent/25 bg-accent-soft px-5 py-4 font-semibold text-accent-dark">
                <CheckCircle2 className="size-5" /> Nothing had to be thrown out: every line above was built only from your facts.
              </div>
            ) : (
              <div className="space-y-3">
                {r.rejected.map((x, i) => (
                  <div key={i} className="rounded-xl border border-danger/30 bg-danger-soft p-4 text-danger">
                    <p className="flex items-start gap-2 font-bold">
                      <XCircle className="mt-0.5 size-5 shrink-0" /> <span className="line-through decoration-danger/50">{x.text}</span>
                    </p>
                    <ul className="mt-2 list-inside list-disc pl-7 text-sm">
                      {x.violations.map((v, j) => (
                        <li key={j}>{violationText(v)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </section>

          {r.gaps.length > 0 && (
            <section>
              <SectionTitle>Not claimed, and how to earn it</SectionTitle>
              <div className="space-y-4">
                {r.gaps.map((g) => (
                  <Card key={g.skill} className="p-5">
                    <p className="flex items-center gap-2 font-bold">
                      <Lightbulb className="size-5 text-warn" /> {g.skill}
                      <Badge tone="warn">Not claimed</Badge>
                    </p>
                    <p className="mt-1 text-sm text-muted">{g.message}</p>
                    {g.earn_it.length > 0 ? (
                      <ul className="mt-3 space-y-2">
                        {g.earn_it.slice(0, 2).map((e) => (
                          <li key={e.opportunity_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-paper px-4 py-3">
                            <div className="min-w-0 flex-1">
                              <p className="truncate font-semibold">{e.title}</p>
                              <p className="text-xs text-muted">
                                {e.org} &middot; {e.type}
                              </p>
                            </div>
                            {e.apply_url ? (
                              <a href={e.apply_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline">
                                Earn it <ExternalLink className="size-4" />
                              </a>
                            ) : (
                              <Link to="/feed" className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline">
                                Earn it <ArrowRight className="size-4" />
                              </Link>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-3 text-sm text-faint">No open opportunity on the platform would earn this yet.</p>
                    )}
                  </Card>
                ))}
              </div>
            </section>
          )}
        </div>

        <aside className="space-y-8">
          <section>
            <SectionTitle>Ready to submit</SectionTitle>
            <Card className="p-5">
              <ul className="space-y-2.5 text-sm">
                {r.pack.checklist.map((c, i) => (
                  <li key={i} className="flex items-start gap-2.5">
                    <FileCheck2 className="mt-0.5 size-4 shrink-0 text-accent" /> <span>{c}</span>
                  </li>
                ))}
              </ul>
              {r.pack.external && r.pack.apply_url ? (
                <a href={r.pack.apply_url} target="_blank" rel="noreferrer" className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-dark">
                  Open the posting <ExternalLink className="size-4" />
                </a>
              ) : (
                <Link to="/applications" className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-dark">
                  Go to applications <ArrowRight className="size-4" />
                </Link>
              )}
            </Card>
          </section>

          <section>
            <SectionTitle>Your facts</SectionTitle>
            <Card className="divide-y divide-line">
              {facts.map((f) => {
                const on = litFacts.has(f.id) || hoverFact === f.id;
                return (
                  <div
                    key={f.id}
                    onMouseEnter={() => setHoverFact(f.id)}
                    onMouseLeave={() => setHoverFact(null)}
                    className={cx("px-4 py-3 text-sm transition-colors", on ? "bg-accent-soft" : anyHover ? "opacity-50" : "")}
                  >
                    <p className="font-semibold">{f.value}</p>
                    <div className="mt-1.5">
                      <SourceBadge source={f.source} />
                    </div>
                  </div>
                );
              })}
            </Card>
          </section>
        </aside>
      </div>
    </div>
  );
}

function Line({ line, lit, dim, onEnter, onLeave, factById }: { line: TailorLine; lit: boolean; dim: boolean; onEnter: () => void; onLeave: () => void; factById: Map<string, Fact> }) {
  return (
    <div onMouseEnter={onEnter} onMouseLeave={onLeave} className={cx("px-6 py-4 transition-colors", lit ? "bg-accent-soft" : "hover:bg-accent-soft/50", dim && "opacity-60")}>
      <p className="text-lg font-semibold leading-snug">{line.text}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {line.sources.map((s) => (
          <SourceBadge key={s} source={s} />
        ))}
        <span className="text-xs text-faint">
          from {line.fact_ids.length} {line.fact_ids.length === 1 ? "fact" : "facts"}: {line.fact_ids.map((i) => factById.get(i)?.value.slice(0, 28) ?? i).join(" · ")}
        </span>
      </div>
    </div>
  );
}
