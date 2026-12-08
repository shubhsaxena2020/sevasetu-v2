import { useEffect, useState } from "react";
import { Search, ShieldAlert } from "lucide-react";
import { api, OPP_TYPES, type Opportunity, type OppType } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { TYPE_LABEL } from "../../lib/format";
import OpportunityCard from "../../components/OpportunityCard";
import { Button, cx, Empty, ErrorBox, PageHeader, Spinner } from "../../components/ui";

const PAGE = 24;

export default function Feed() {
  const { epoch } = useSession();
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const [types, setTypes] = useState<OppType[]>([]);
  const [remote, setRemote] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [offset, setOffset] = useState(0);
  const [rows, setRows] = useState<Opportunity[]>([]);

  const filterKey = [epoch, applied, types.join(), remote, hidden].join("|");
  useEffect(() => {
    setOffset(0);
    setRows([]);
  }, [filterKey]);

  const res = useAsync(
    () => api.search({ q: applied, type: types, remote: remote || undefined, show_hidden: hidden, limit: PAGE, offset }),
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
        <button
          onClick={() => setHidden((h) => !h)}
          aria-pressed={hidden}
          className={cx(
            "flex cursor-pointer items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 ring-inset transition-colors",
            hidden ? "bg-danger text-white ring-danger" : "bg-surface text-danger ring-danger/40 hover:bg-danger-soft",
          )}
        >
          <ShieldAlert className="size-4" /> Show what Scam Shield hid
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
    </>
  );
}
