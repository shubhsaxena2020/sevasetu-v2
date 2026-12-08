// Team Agent (organiser): form balanced teams for an event, then repair when someone drops out.
// The roster is a fixed demo cast (synthetic names over seeded profiles); the solving is the live API.
import { useMemo, useState } from "react";
import { CheckCircle2, Clock, LogOut, ShieldCheck, Sparkles, UserX, Users } from "lucide-react";
import { api } from "../../lib/api";
import { apiX, errText, type TeamsResult } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, Empty, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";

interface Person {
  id: string;
  name: string;
  age: number;
  does: string;
}
const ROSTER: Person[] = [
  { id: "p-aarti", name: "Aarti", age: 16, does: "Python (basic), Canva, posters" },
  { id: "p-108d326b46764fb2a86400ab64588ea5", name: "Neha", age: 17, does: "Digital illustration, event planning" },
  { id: "p-d228cbdb802f410d86718bbb5ba17afc", name: "Tanvi", age: 15, does: "Canva, illustration, storytelling" },
  { id: "p-88ff5249b4934a4f98200c08f0abd80f", name: "Rohan", age: 15, does: "Public speaking, event organising" },
  { id: "p-7608382ee99842c08bb5e2af2dab6753", name: "Aman", age: 17, does: "Presentation, classroom facilitation" },
  { id: "p-f500b8de49354d08842b5f35003c3307", name: "Vikram", age: 23, does: "Python, JavaScript, React, Node" },
  { id: "p-04be7fd842614b179c8e4590dc14c48b", name: "Pooja", age: 18, does: "Posters, Canva, social media" },
  { id: "p-c08b5e125fec4b9c9b1ece8a652d2507", name: "Sana", age: 18, does: "Graphic design, college page" },
  { id: "p-3f7bc1bbd7234d1e8756321b69961ab0", name: "Rakesh", age: 22, does: "Public speaking, project management" },
  { id: "p-0cfd2d0bd78542fcbd05f0d39b59c430", name: "Imran", age: 18, does: "Public speaking, team lead" },
  { id: "p-31cf1d985888435eb57ab238afa2e6c1", name: "Suresh", age: 20, does: "C, Python, microcontrollers (Telugu only)" },
];
const BY_ID = new Map(ROSTER.map((p) => [p.id, p]));
const nameOf = (id: string) => BY_ID.get(id)?.name ?? id.slice(0, 8);

export default function TeamAgent() {
  const { epoch, orgId } = useSession();
  const events = useAsync(() => api.search({ limit: 50 }), [epoch]);
  const mine = useMemo(() => (events.data?.items ?? []).filter((o) => o.team && o.org.id === orgId), [events.data, orgId]);
  const [pick, setPick] = useState<string | null>(null);
  const ev = mine.find((o) => o.id === pick) ?? mine.find((o) => o.id === "demo-hack") ?? mine[0];

  const [ledByOrganiser, setLed] = useState(false);
  const [res, setRes] = useState<TeamsResult | null>(null);
  const [formMs, setFormMs] = useState<number | null>(null);
  const [repair, setRepair] = useState<{ who: string; ms: number; before: string[][]; res: TeamsResult } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [gone, setGone] = useState<string[]>([]);

  const members = ROSTER.map((p) => p.id).filter((id) => !gone.includes(id));

  async function form() {
    if (!ev) return;
    setBusy("form");
    setErr(null);
    setRepair(null);
    setGone([]);
    const t0 = performance.now();
    try {
      setRes(await apiX.formTeams(ev.id, ROSTER.map((p) => p.id), ledByOrganiser));
      setFormMs(Math.round(performance.now() - t0));
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(null);
    }
  }
  async function drop(id: string) {
    if (!ev || !res) return;
    setBusy(id);
    setErr(null);
    const t0 = performance.now();
    try {
      const before = res.teams;
      const r = await apiX.repairTeams(ev.id, members, res.teams, id, ledByOrganiser);
      setRepair({ who: id, ms: Math.round(performance.now() - t0), before, res: r });
      setGone((g) => [...g, id]);
      setRes(r);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Team Agent" lead="Forms balanced teams for your event: every role covered, a shared language, and 15 to 17 year-olds only with other 15 to 17 year-olds. When someone drops out, it re-solves in a blink." />
      {events.error ? (
        <ErrorBox error={events.error} onRetry={events.reload} />
      ) : !events.data ? (
        <Spinner />
      ) : !ev ? (
        <Empty title="No event with a team spec">Switch to the organiser persona (Awadh Code Club) in the sidebar.</Empty>
      ) : (
        <div className="space-y-8">
          <Card className="flex flex-wrap items-center gap-x-8 gap-y-4 p-6">
            <label className="block text-sm font-semibold text-muted">
              Event
              <select value={ev.id} onChange={(e) => setPick(e.target.value)} className="mt-1 block w-72 max-w-full cursor-pointer rounded-lg border border-line-strong bg-surface px-3 py-2.5 text-sm font-semibold text-ink">
                {mine.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.title}
                  </option>
                ))}
              </select>
            </label>
            <div className="text-sm">
              <p className="font-semibold text-muted">Team spec</p>
              <p className="mt-1 font-bold">
                {ev.team!.min} to {ev.team!.max} people &middot; roles: {ev.team!.roles?.join(", ") ?? "any"}
              </p>
            </div>
            <label className="flex cursor-pointer items-center gap-2.5 text-sm font-semibold">
              <input type="checkbox" className="size-4 accent-[var(--color-accent)]" checked={ledByOrganiser} onChange={(e) => setLed(e.target.checked)} />
              <span>
                Organiser-led teams
                <span className="block text-xs font-normal text-muted">allows mixing under-18s with adults</span>
              </span>
            </label>
            <Button className="ml-auto" size="lg" busy={busy === "form"} onClick={form}>
              <Sparkles className="size-5" /> {res ? "Re-form teams" : "Form teams"}
            </Button>
          </Card>

          {err && <ErrorBox error={new Error(err)} />}

          {!res && (
            <section>
              <SectionTitle>Registered participants ({ROSTER.length}, synthetic names)</SectionTitle>
              <Card className="divide-y divide-line">
                {ROSTER.map((p) => (
                  <PersonRow key={p.id} p={p} />
                ))}
              </Card>
            </section>
          )}

          {res && (
            <section className="space-y-5">
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone="accent">
                  <ShieldCheck className="size-3.5" /> Solver: {res.status.toLowerCase()}
                </Badge>
                <Badge>{res.teams.length} teams</Badge>
                <Badge tone={res.unplaced.length ? "warn" : "neutral"}>{res.unplaced.length} not placed</Badge>
                {repair ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3 py-1 text-xs font-bold text-white">
                    <Clock className="size-3.5" /> {nameOf(repair.who)} dropped out: rebalanced in {repair.ms} ms
                  </span>
                ) : (
                  formMs != null && (
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted">
                      <Clock className="size-3.5" /> formed in {formMs} ms
                    </span>
                  )
                )}
              </div>

              <div className="grid gap-5 lg:grid-cols-2">
                {res.teams.map((team, i) => {
                  const ex = res.explanations[i];
                  const allMinors = team.every((id) => (BY_ID.get(id)?.age ?? 99) < 18);
                  const noMinors = team.every((id) => (BY_ID.get(id)?.age ?? 0) >= 18);
                  const prev = repair ? new Set(repair.before.flat()) : null;
                  return (
                    <Card key={i} className="rise p-6">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="flex items-center gap-2 text-xl font-extrabold">
                          <Users className="size-5 text-accent" /> Team {i + 1}
                        </h3>
                        <div className="flex flex-wrap gap-1.5">
                          <Badge tone="info">{ex?.language ?? "language"}</Badge>
                          {allMinors && <Badge tone="warn">All under 18</Badge>}
                          {noMinors && <Badge>All adults</Badge>}
                          {!allMinors && !noMinors && <Badge tone="danger">Mixed ages (organiser-led)</Badge>}
                        </div>
                      </div>
                      <div className="mt-4 flex flex-wrap gap-2">
                        {Object.entries(ex?.roles ?? {}).map(([role, who]) => (
                          <span key={role} className="inline-flex items-center gap-1.5 rounded-lg bg-accent-soft px-3 py-1.5 text-sm font-bold text-accent-dark">
                            <CheckCircle2 className="size-4" /> {role}: {nameOf(who)}
                          </span>
                        ))}
                      </div>
                      <ul className="mt-4 divide-y divide-line">
                        {team.map((id) => (
                          <li key={id} className="flex items-center gap-3 py-2.5">
                            <PersonLine id={id} moved={!!prev && !repair!.before[i]?.includes(id)} />
                            <button
                              onClick={() => drop(id)}
                              disabled={busy !== null}
                              title="Simulate this person dropping out"
                              className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-faint hover:bg-danger-soft hover:text-danger disabled:opacity-40"
                            >
                              <LogOut className="size-3.5" /> Drops out
                            </button>
                          </li>
                        ))}
                      </ul>
                      <p className="mt-2 text-xs text-faint">{(ex?.skills ?? []).filter((s) => !s.startsWith("Languages")).length} distinct skills across the team</p>
                    </Card>
                  );
                })}
              </div>

              {(res.unplaced.length > 0 || repair) && (
                <Card className="p-6">
                  {repair && (
                    <p className="mb-3 flex items-center gap-2 font-bold">
                      <UserX className="size-5 text-danger" /> {nameOf(repair.who)} dropped out. Everyone else stayed where they were whenever the rules allowed.
                    </p>
                  )}
                  {res.unplaced.length > 0 && (
                    <>
                      <p className="text-sm font-bold uppercase tracking-wider text-muted">Not placed</p>
                      <ul className="mt-2 space-y-1.5">
                        {res.unplaced.map((id) => (
                          <li key={id} className="flex flex-wrap items-center gap-2 text-sm">
                            <Badge>
                              {nameOf(id)}, {BY_ID.get(id)?.age}
                            </Badge>
                            <span className="text-muted">{res.unplaced_reasons?.[id] ?? "no team fit every rule"}</span>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </Card>
              )}
            </section>
          )}
        </div>
      )}
    </>
  );
}

function PersonRow({ p }: { p: Person }) {
  return (
    <div className="flex items-center gap-3 px-5 py-3">
      <PersonLine id={p.id} />
    </div>
  );
}

function PersonLine({ id, moved }: { id: string; moved?: boolean }) {
  const p = BY_ID.get(id);
  return (
    <div className="flex min-w-0 flex-1 items-center gap-3">
      <span className={cx("grid size-9 shrink-0 place-items-center rounded-full text-xs font-bold", (p?.age ?? 99) < 18 ? "bg-warn-soft text-warn" : "bg-line text-muted")}>{(p?.name ?? "?").slice(0, 2).toUpperCase()}</span>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-2 text-sm font-bold">
          {p?.name ?? id} <span className="font-medium text-muted">{p?.age}</span>
          {p && p.age < 18 && <Badge tone="warn">Under 18</Badge>}
          {moved && <Badge tone="accent">Moved here</Badge>}
        </p>
        <p className="truncate text-xs text-muted">{p?.does}</p>
      </div>
    </div>
  );
}
