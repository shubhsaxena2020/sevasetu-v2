import { useEffect, useState } from "react";
import { ChevronDown, Search, ShieldAlert } from "lucide-react";
import { api, OPP_TYPES, type Opportunity, type OppType } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { reasonText, TYPE_LABEL } from "../../lib/format";
import OpportunityCard from "../../components/OpportunityCard";
import { Button, cx, Empty, ErrorBox, PageHeader, Spinner } from "../../components/ui";

const PAGE = 24;

export default function Feed() {
  const { epoch } = useSession();
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const [types, setTypes] = useState<OppType[]>([]);
  const [remote, setRemote] = useState(false);
  const [offset, setOffset] = useState(0);
  const [rows, setRows] = useState<Opportunity[]>([]);

  const filterKey = [epoch, applied, types.join(), remote].join("|");
  useEffect(() => {
    setOffset(0);
    setRows([]);
  }, [filterKey]);

  const res = useAsync(
    () => api.search({ q: applied, type: types, remote: remote || undefined, limit: PAGE, offset }),
    [filterKey, offset],
  );
  useEffect(() => {
    const d = res.data;
    if (d) setRows((r) => (d.offset === 0 ? d.items : r.some((x) => x.id === d.items[0]?.id) ? r : [...r, ...d.items]));
  }, [res.data]);
  const toggle = (t: OppType) => setTypes((s) => (s.includes(t) ? s.filter((x) => x !== t) : [...s, t]));

  return (
    <>
      <PageHeader
        title="Opportunities"
        lead="Everything you are allowed to apply for, on every rung: volunteering to jobs. Duplicates collapse into one card, and Scam Shield tells you why it hid something."
      />
      <form
        className="mb-4 flex gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setApplied(q.trim());
        }}
      >
        <label className="relative flex-1">
          <span className="sr-only">Search opportunities</span>
          <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-faint" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by skill or title, e.g. design, scratch, hackathon"
            className="w-full rounded-xl border border-line-strong bg-surface py-3.5 pl-12 pr-4 text-base shadow-sm placeholder:text-faint focus:border-accent focus:outline-none"
          />
        </label>
        <Button size="lg" type="submit">
          Search
        </Button>
      </form>
      <div className="mb-8 flex flex-wrap items-center gap-2">
        {OPP_TYPES.map((t) => (
          <button
            key={t}
            onClick={() => toggle(t)}
            aria-pressed={types.includes(t)}
            className={cx(
              "cursor-pointer rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 ring-inset transition-colors",
              types.includes(t) ? "bg-accent text-white ring-accent" : "bg-surface text-muted ring-line-strong hover:bg-paper",
            )}
          >
            {TYPE_LABEL[t]}
          </button>
        ))}
        <span className="mx-1 h-5 w-px bg-line-strong" />
        <button
          onClick={() => setRemote((r) => !r)}
          aria-pressed={remote}
          className={cx("cursor-pointer rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 ring-inset transition-colors", remote ? "bg-ink text-white ring-ink" : "bg-surface text-muted ring-line-strong hover:bg-paper")}
        >
          Remote only
        </button>
      </div>

      {res.error ? (
        <ErrorBox error={res.error} onRetry={res.reload} />
      ) : !res.data || (rows.length === 0 && res.loading) ? (
        <Spinner label="Searching" />
      ) : res.data.total === 0 ? (
        <Empty title="Nothing matches">Try a broader search or clear the filters.</Empty>
      ) : (
        <>
          <p className="mb-4 text-sm font-semibold text-muted">
            {res.data.total.toLocaleString("en-IN")} {res.data.total === 1 ? "opportunity" : "opportunities"} after removing duplicates
          </p>
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {rows.map((o) => (
              <OpportunityCard key={o.id} o={o} />
            ))}
          </div>
          {rows.length < res.data.total && (
            <div className="mt-8 text-center">
              <Button variant="secondary" onClick={() => setOffset(rows.length)} busy={res.loading}>
                Show more
              </Button>
            </div>
          )}
        </>
      )}
      <HiddenByScamShield q={applied} types={types} remote={remote} epoch={epoch} />
    </>
  );
}

/** What Scam Shield kept out of the feed above, with the plain reasons, collapsed until opened. */
function HiddenByScamShield({ q, types, remote, epoch }: { q: string; types: OppType[]; remote: boolean; epoch: number }) {
  const res = useAsync(
    () => api.search({ q, type: types, remote: remote || undefined, hidden_only: true, limit: 50 }),
    [epoch, q, types.join(), remote],
  );
  const d = res.data;
  if (!d || d.total === 0) return null;
  return (
    <details className="group mt-10 rounded-xl border border-danger/40 bg-danger-soft/40 p-4">
      <summary className="flex cursor-pointer list-none items-center gap-2 font-bold text-danger">
        <ShieldAlert className="size-5" /> Hidden by Scam Shield ({d.total})
        <ChevronDown className="ml-auto size-4 transition-transform group-open:rotate-180" />
      </summary>
      <p className="mt-2 text-sm text-muted">These look unsafe, so they are not in your feed and the agent will not apply to them.</p>
      <ul className="mt-3 space-y-3">
        {d.items.map((o) => (
          <li key={o.id} className="rounded-lg bg-surface p-3 ring-1 ring-line">
            <p className="font-semibold">{o.title}</p>
            <p className="text-sm text-muted">{o.org.name}</p>
            <ul className="mt-1 list-inside list-disc text-sm text-danger">
              {o.trust.reasons.map((r) => (
                <li key={r}>{reasonText(r)}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </details>
  );
}
