import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Check, Play } from "lucide-react";
import { api, ApiError, OPP_TYPES, type Mandate, type OppType } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { TYPE_LABEL } from "../../lib/format";
import { Button, Card, cx, ErrorBox, PageHeader, Spinner } from "../../components/ui";

type Form = Omit<Mandate, "person_id" | "version" | "expires_at"> & { expires: string };

const inOneYear = () => new Date(Date.now() + 365 * 864e5).toISOString().slice(0, 10);
const toForm = (m: Mandate | null): Form => ({
  types: m?.types ?? [...OPP_TYPES],
  min_fit: m?.min_fit ?? 0.7,
  cap_daily: m?.cap_daily ?? 3,
  cap_weekly: m?.cap_weekly ?? 10,
  cap_per_org: m?.cap_per_org ?? 1,
  comp_floor: m?.comp_floor ?? null,
  locations: m?.locations ?? [],
  excluded_orgs: m?.excluded_orgs ?? [],
  approval_above: m?.approval_above ?? null,
  expires: m?.expires_at ? m.expires_at.slice(0, 10) : inOneYear(),
});

export default function MandatePage() {
  const { epoch } = useSession();
  const me = useAsync(() => api.me(), [epoch]);
  const [f, setF] = useState<Form | null>(null);
  const [version, setVersion] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [err, setErr] = useState<Error | null>(null);

  useEffect(() => {
    if (me.data) {
      setF(toForm(me.data.mandate));
      setVersion(me.data.mandate?.version ?? null);
    }
  }, [me.data]);

  if (me.error) return <ErrorBox error={me.error} onRetry={me.reload} />;
  if (!f) return <Spinner />;
  const set = <K extends keyof Form>(k: K, v: Form[K]) => {
    setSaved(false);
    setF((x) => (x ? { ...x, [k]: v } : x));
  };

  async function save() {
    if (!f) return;
    setBusy(true);
    setErr(null);
    try {
      const { expires, ...rest } = f;
      const m = await api.putMandate({ ...rest, expires_at: `${expires}T23:59:00+05:30` });
      setVersion(m.version ?? null);
      setSaved(true);
    } catch (e) {
      setErr(e instanceof ApiError ? new Error(typeof e.detail === "string" ? e.detail : e.message) : (e as Error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Mandate"
        lead="The rules your agent works inside. It can never act outside them, and every change becomes a new version that your applications are stamped with."
        actions={version != null && <span className="rounded-full bg-accent-soft px-3 py-1 text-sm font-bold text-accent-dark">Version {version}</span>}
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Card className="p-6">
            <Label title="What it may apply for" hint="Types you are open to. Anything else is skipped with a reason." />
            <div className="flex flex-wrap gap-2">
              {OPP_TYPES.map((t) => {
                const on = f.types.includes(t);
                return (
                  <button
                    key={t}
                    aria-pressed={on}
                    onClick={() => set("types", on ? f.types.filter((x) => x !== t) : ([...f.types, t] as OppType[]))}
                    className={cx("flex cursor-pointer items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold ring-1 ring-inset", on ? "bg-accent text-white ring-accent" : "bg-surface text-muted ring-line-strong hover:bg-paper")}
                  >
                    {on && <Check className="size-4" />}
                    {TYPE_LABEL[t]}
                  </button>
                );
              })}
            </div>
          </Card>

          <Card className="p-6">
            <Label title="Minimum fit" hint="Skip anything that matches your profile less than this." />
            <div className="flex items-center gap-5">
              <input type="range" min={0} max={1} step={0.05} value={f.min_fit} onChange={(e) => set("min_fit", Number(e.target.value))} className="h-2 flex-1 cursor-pointer accent-accent" aria-label="Minimum fit" />
              <span className="w-16 text-right text-3xl font-extrabold tabular-nums">{Math.round(f.min_fit * 100)}%</span>
            </div>
          </Card>

          <Card className="p-6">
            <Label title="Application budget" hint="Caps stop the agent spraying applications. The best few win, not the most." />
            <div className="grid grid-cols-3 gap-4">
              <Num label="Per day" value={f.cap_daily} max={20} onChange={(v) => set("cap_daily", v)} />
              <Num label="Per week" value={f.cap_weekly} max={60} onChange={(v) => set("cap_weekly", v)} />
              <Num label="Per organisation" value={f.cap_per_org} max={5} onChange={(v) => set("cap_per_org", v)} />
            </div>
          </Card>

          <Card className="p-6">
            <div className="grid gap-6 md:grid-cols-2">
              <div>
                <Label title="Pay floor" hint="Skip paid work below this amount (rupees). Leave empty for none." />
                <input
                  type="number"
                  min={0}
                  value={f.comp_floor ?? ""}
                  onChange={(e) => set("comp_floor", e.target.value === "" ? null : Number(e.target.value))}
                  placeholder="No floor"
                  className="w-full rounded-lg border border-line-strong px-3 py-2.5 text-base focus:border-accent focus:outline-none"
                />
              </div>
              <div>
                <Label title="Ask me before applying" hint="When expected value is above this, the agent waits for your click." />
                <input
                  type="number"
                  min={0}
                  step={0.05}
                  value={f.approval_above ?? ""}
                  onChange={(e) => set("approval_above", e.target.value === "" ? null : Number(e.target.value))}
                  placeholder="Never ask"
                  className="w-full rounded-lg border border-line-strong px-3 py-2.5 text-base focus:border-accent focus:outline-none"
                />
              </div>
              <TagField label="Locations" hint="Cities you can travel to. Empty means anywhere, plus remote." value={f.locations} onChange={(v) => set("locations", v)} placeholder="Lucknow, Kanpur" />
              <TagField label="Organisations to exclude" hint="Organisation ids, comma separated." value={f.excluded_orgs} onChange={(v) => set("excluded_orgs", v)} placeholder="None" />
              <div>
                <Label title="Mandate expires" hint="After this date the agent stops until you renew." />
                <input type="date" value={f.expires} onChange={(e) => set("expires", e.target.value)} className="w-full rounded-lg border border-line-strong px-3 py-2.5 text-base focus:border-accent focus:outline-none" />
              </div>
            </div>
          </Card>
        </div>

        <aside className="lg:sticky lg:top-8 lg:self-start">
          <Card className="p-6">
            <h2 className="text-lg font-extrabold">In plain words</h2>
            <p className="mt-2 leading-relaxed text-muted">
              Apply to {f.types.length === OPP_TYPES.length ? "any type" : f.types.map((t) => TYPE_LABEL[t].toLowerCase()).join(", ") || "nothing"} where I fit at least <b className="text-ink">{Math.round(f.min_fit * 100)}%</b>, at most{" "}
              <b className="text-ink">{f.cap_daily}</b> a day and <b className="text-ink">{f.cap_weekly}</b> a week, and only <b className="text-ink">{f.cap_per_org}</b> per organisation
              {f.comp_floor != null && (
                <>
                  , never below <b className="text-ink">{"₹"}{f.comp_floor}</b>
                </>
              )}
              .
            </p>
            <Button size="lg" className="mt-5 w-full" onClick={save} busy={busy} disabled={f.types.length === 0}>
              Save mandate
            </Button>
            {saved && (
              <div className="mt-4 rounded-lg bg-accent-soft p-3 text-sm font-semibold text-accent-dark">
                Saved as version {version}.{" "}
                <Link to="/agent" className="inline-flex items-center gap-1 underline">
                  <Play className="size-3.5" /> Run my agent
                </Link>
              </div>
            )}
            {err && <p className="mt-3 text-sm text-danger">{err.message}</p>}
          </Card>
        </aside>
      </div>
    </>
  );
}

function Label({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-base font-extrabold">{title}</h2>
      <p className="text-sm text-muted">{hint}</p>
    </div>
  );
}

function Num({ label, value, max, onChange }: { label: string; value: number; max: number; onChange: (v: number) => void }) {
  return (
    <div>
      <div className="mb-1.5 text-sm font-semibold text-muted">{label}</div>
      <div className="flex items-center overflow-hidden rounded-lg border border-line-strong">
        <button aria-label={`Fewer ${label}`} onClick={() => onChange(Math.max(0, value - 1))} className="cursor-pointer px-3.5 py-2.5 text-lg font-bold text-muted hover:bg-paper">
          &minus;
        </button>
        <span className="flex-1 text-center text-2xl font-extrabold tabular-nums">{value}</span>
        <button aria-label={`More ${label}`} onClick={() => onChange(Math.min(max, value + 1))} className="cursor-pointer px-3.5 py-2.5 text-lg font-bold text-muted hover:bg-paper">
          +
        </button>
      </div>
    </div>
  );
}

function TagField({ label, hint, value, onChange, placeholder }: { label: string; hint: string; value: string[]; onChange: (v: string[]) => void; placeholder: string }): ReactNode {
  const [text, setText] = useState(value.join(", "));
  return (
    <div>
      <Label title={label} hint={hint} />
      <input
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          onChange(e.target.value.split(",").map((s) => s.trim()).filter(Boolean));
        }}
        placeholder={placeholder}
        className="w-full rounded-lg border border-line-strong px-3 py-2.5 text-base focus:border-accent focus:outline-none"
      />
    </div>
  );
}
