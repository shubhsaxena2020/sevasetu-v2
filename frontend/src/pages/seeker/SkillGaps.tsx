// Skill gaps: the 1-3 skills that would open the most extra postings you are allowed to apply for.
// Every number is computed by the API from the demo database; the pay median needs at least `min_n` postings.
import { ExternalLink, GraduationCap } from "lucide-react";
import { apiX, type SkillGap } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Card, Empty, ErrorBox, PageHeader, SectionTitle, Spinner, Stat } from "../../components/ui";

const inr = (n: number) => `₹${Math.round(Math.abs(n)).toLocaleString("en-IN")}`;

function payLine(s: SkillGap, minN: number) {
  if (s.median_pay_inr_month === null) {
    return `Median pay: not enough data (${s.pay_n} of these ${s.pay_n === 1 ? "posting states" : "postings state"} pay, we need ${minN})`;
  }
  const base = `Median pay ${inr(s.median_pay_inr_month)} a month (${s.pay_n} postings state pay)`;
  const d = s.median_pay_delta_inr_month;
  if (d === null) return `${base}; not enough data to compare with what you can apply for today`;
  return `${base}, ${d >= 0 ? "+" : "-"}${inr(d)} a month against what you can apply for today`;
}

export default function SkillGaps() {
  const { epoch } = useSession();
  const d = useAsync(() => apiX.skillGaps(), [epoch]);
  if (d.error) return <ErrorBox error={d.error} onRetry={d.reload} />;
  if (!d.data) return <Spinner label="Working out your skill gaps" />;
  const g = d.data;
  const max = Math.max(1, ...g.skills.map((s) => s.unlocks));

  return (
    <>
      <PageHeader
        title="Skill gaps"
        lead="Which skills would open the most extra postings for you. Only postings you may apply for count: your age and the types in your mandate."
      />
      <p className="-mt-4 mb-6 text-sm text-muted">{g.label}</p>

      <Card className="mb-8 grid grid-cols-2 gap-8 p-8 md:grid-cols-4">
        <Stat value={g.eligible_postings} label="Open postings you may apply for" />
        <Stat value={g.reachable_now} label="Already match your skills" tone="accent" />
        <Stat value={g.one_or_two_skills_away} label="One or two skills away" />
        <Stat value={g.total_unlocked} label="Unlocked by the picks below" tone="accent" />
      </Card>

      {g.skills.length === 0 ? (
        <Empty title="No close gaps found">No open posting you may apply for is only one or two skills away from your profile.</Empty>
      ) : (
        <section className="space-y-5">
          <SectionTitle>Best skills to add, most postings first</SectionTitle>
          {g.skills.map((s, i) => (
            <Card key={s.skill} className="p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-3">
                <h3 className="text-2xl font-extrabold tracking-tight">
                  {i + 1}. {s.skill}
                </h3>
                <Badge tone="accent">+{s.unlocks} postings</Badge>
              </div>
              <p className="mt-1 text-lg">
                Learning {s.skill} unlocks <strong>{s.unlocks}</strong> more open {s.unlocks === 1 ? "posting" : "postings"} you are allowed to apply for.
              </p>
              <div className="mt-3 h-3 rounded-full bg-paper ring-1 ring-inset ring-line" aria-hidden>
                <div className="h-full rounded-full bg-accent" style={{ width: `${(100 * s.unlocks) / max}%` }} />
              </div>
              <p className="mt-3 text-sm text-muted">{payLine(s, g.min_n)}</p>
              <p className="mt-1 text-sm text-muted">
                {Object.entries(s.by_type)
                  .map(([t, n]) => `${n} ${t}`)
                  .join(", ")}
                {s.unlocks_alone !== s.unlocks && ` · ${s.unlocks_alone} need only this skill`}
              </p>
              {s.examples.length > 0 && <p className="mt-1 text-sm text-muted">For example: {s.examples.join("; ")}</p>}

              <div className="mt-4 border-t border-line pt-4">
                <h4 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-muted">
                  <GraduationCap className="size-4" /> Where to earn it on the platform
                </h4>
                {s.learn_it.length === 0 ? (
                  <p className="text-sm text-muted">Nothing on the platform lists this skill yet.</p>
                ) : (
                  <ul className="space-y-2">
                    {s.learn_it.map((o) => (
                      <li key={o.opportunity_id} className="text-sm">
                        <span className="font-semibold">{o.title}</span> <Badge>{o.type}</Badge> <span className="text-muted">{o.org}</span>
                        {o.apply_url && (
                          <a href={o.apply_url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 font-semibold text-accent underline">
                            Open <ExternalLink className="size-3.5" />
                          </a>
                        )}
                        <div className="text-muted">{o.why}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          ))}
        </section>
      )}
      <p className="mt-8 max-w-3xl text-sm text-muted">
        How it works: {g.method} Skills you already show on your passport are never suggested. Postings listed on several sites count once.
      </p>
    </>
  );
}
