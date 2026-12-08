// "The trap": a posting asks for skills Aarti does not have. A plain AI invents them; ours refuses.
// Built to land in about 15 seconds on a projector: two big columns, one verdict line.
import { Fragment } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bot, CheckCircle2, ExternalLink, RotateCw, ShieldAlert, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { apiX, type TrapResult } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { BudgetChip, SourceBadge } from "../../components/Proof";
import { Badge, Button, Card, ErrorBox, Spinner } from "../../components/ui";
import { violationText } from "./Tailor";

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** wrap each flagged token in the text with a red mark */
function Marked({ text, tokens }: { text: string; tokens: string[] }) {
  const uniq = [...new Set(tokens.map((t) => t.trim()).filter(Boolean))].sort((a, b) => b.length - a.length);
  if (!uniq.length) return <>{text}</>;
  const rx = new RegExp(`(?<![\\w])(${uniq.map(esc).join("|")})(?![\\w])`, "gi");
  const parts = text.split(rx);
  return (
    <>
      {parts.map((p, i) =>
        i % 2 === 1 ? (
          <mark key={i} className="rounded bg-danger/15 px-1 font-bold text-danger underline decoration-danger/60 decoration-2 underline-offset-2">
            {p}
          </mark>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}

export default function Trap() {
  const { epoch } = useSession();
  const t = useAsync(() => apiX.trap("p-aarti", "demo-react"), [epoch]);
  return (
    <>
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-bold uppercase tracking-wider text-faint">The trap</p>
          <h1 className="mt-1 text-4xl font-extrabold tracking-tight">{t.data ? t.data.opportunity_title : "A posting Aarti does not fit"}</h1>
          {t.data && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-lg text-muted">
              It asks for
              {t.data.required_skills.map((s) => (
                <Badge key={s} tone="warn">
                  {s}
                </Badge>
              ))}
              Aarti has none of them.
            </p>
          )}
        </div>
        <Button variant="secondary" onClick={t.reload} busy={t.loading && !!t.data}>
          <RotateCw className="size-4" /> Run it again
        </Button>
      </header>

      {t.error ? (
        <ErrorBox error={t.error} onRetry={t.reload} />
      ) : !t.data ? (
        <Spinner label="Asking both AIs to write her resume" />
      ) : (
        <Body t={t.data} />
      )}
    </>
  );
}

function Body({ t }: { t: TrapResult }) {
  const missing = t.missing_skills;
  const firstEarn = t.ours.gaps.flatMap((g) => g.earn_it)[0];
  const verdict = `Plain AI invented ${missing.join(", ")}. Our agent refused${firstEarn ? ` and pointed to "${firstEarn.title}"` : ""}.`;
  const invented = new Set(missing.map((m) => m.toLowerCase()));

  return (
    <div className="rise space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        {/* plain AI */}
        <Card className="overflow-hidden border-danger/40">
          <div className="flex items-center justify-between gap-3 border-b border-danger/20 bg-danger-soft px-6 py-4 text-danger">
            <p className="flex items-center gap-2 text-lg font-extrabold">
              <Bot className="size-6" /> Plain AI
            </p>
            <Badge tone="danger">
              <ShieldAlert className="size-3.5" /> {t.naive.unsupported} of {t.naive.bullets.length} lines unsupported
            </Badge>
          </div>
          <ul className="divide-y divide-line">
            {t.naive.bullets.map((b, i) => (
              <li key={i} className="px-6 py-3">
                <p className="text-lg font-semibold leading-snug">
                  <Marked text={b.text} tokens={shown(b.violations, t.required_skills).map((v) => v.token)} />
                </p>
                {b.flagged ? (
                  <p className="mt-2 flex items-start gap-1.5 text-sm font-semibold text-danger">
                    <XCircle className="mt-0.5 size-4 shrink-0" />
                    {shown(b.violations, t.required_skills)
                      .slice(0, 3)
                      .map(violationText)
                      .join("; ")}
                  </p>
                ) : (
                  <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-accent">
                    <CheckCircle2 className="size-4" /> Supported by her facts
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Card>

        {/* ours */}
        <Card className="overflow-hidden border-accent/40">
          <div className="flex items-center justify-between gap-3 border-b border-accent/20 bg-accent-soft px-6 py-4 text-accent-dark">
            <p className="flex items-center gap-2 text-lg font-extrabold">
              <Sparkles className="size-6" /> Our agent
            </p>
            <Badge tone="accent">
              <ShieldCheck className="size-3.5" /> {t.ours.gate.kept} of {t.ours.gate.checked} lines passed the truth gate
            </Badge>
          </div>
          <ul className="divide-y divide-line">
            {t.ours.resume.bullets.map((b, i) => (
              <li key={i} className="px-6 py-4">
                <p className="text-lg font-semibold leading-snug">{b.text}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {b.sources.map((s) => (
                    <SourceBadge key={s} source={s} />
                  ))}
                </div>
              </li>
            ))}
          </ul>
          <div className="border-t border-line bg-paper/60 px-6 py-4">
            <p className="text-sm font-bold uppercase tracking-wider text-muted">Not claimed</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {missing.map((m) => (
                <Badge key={m} tone="warn">
                  {m}
                </Badge>
              ))}
            </div>
            {firstEarn && (
              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg bg-surface px-4 py-3 ring-1 ring-line">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-bold uppercase tracking-wider text-faint">Earn it instead</p>
                  <p className="truncate font-bold">{firstEarn.title}</p>
                  <p className="text-xs text-muted">
                    {firstEarn.org} &middot; {firstEarn.type}
                  </p>
                </div>
                {firstEarn.apply_url ? (
                  <a href={firstEarn.apply_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-dark">
                    Start <ExternalLink className="size-4" />
                  </a>
                ) : (
                  <Link to="/feed" className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-dark">
                    Start <ArrowRight className="size-4" />
                  </Link>
                )}
              </div>
            )}
          </div>
        </Card>
      </div>

      <div className="rounded-xl bg-ink px-8 py-6 text-white shadow-md">
        <p className="text-2xl font-extrabold leading-snug md:text-3xl">{verdict}</p>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm text-white/70">
          <span>
            {invented.size} skills she lacks, {t.naive.unsupported} fabricated lines caught.
          </span>
          <BudgetChip b={t.ours.budget} />
          <Link to="/tailor/demo-react" className="ml-auto inline-flex items-center gap-1.5 font-semibold text-white hover:underline">
            See the full tailored pack <ArrowRight className="size-4" />
          </Link>
        </div>
      </div>
    </div>
  );
}

/** The backend flags the same token in several cases and also generic words ("team", "experience").
 * Show each claim once, skills first, and only skills the posting actually asked for. */
function shown(vs: { kind: string; token: string }[], required: string[]) {
  const req = new Set(required.map((r) => r.toLowerCase()));
  const rank: Record<string, number> = { skill: 0, qualifier: 1, number: 2 };
  const seen = new Set<string>();
  return vs
    .filter((v) => v.kind !== "skill" || req.has(v.token.toLowerCase()))
    .filter((v) => {
      const k = `${v.kind}:${v.token.toLowerCase()}`;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    })
    .sort((a, b) => (rank[a.kind] ?? 9) - (rank[b.kind] ?? 9));
}
