import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { BadgeCheck, Link2, Maximize2, ShieldAlert, ShieldCheck, Undo2, X } from "lucide-react";
import { api, type ApiError, type IssuedCredential, type LedgerView } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, cx, Empty, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";
import { verifyUrl } from "../seeker/Passport";

const short = (h: string) => `${h.slice(0, 8)}…${h.slice(-4)}`;
const KIND: Record<string, string> = { credential: "Credential issued", decision: "Decision recorded", consent: "Consent recorded", contribution: "Contribution recorded" };
const kindLabel = (k: string) => KIND[k] ?? `${k.charAt(0).toUpperCase()}${k.slice(1)}`;

export default function Proof() {
  const { persona } = useSession();
  const canIssue = persona.role === "organiser";
  const [tick, setTick] = useState(0);
  return (
    <>
      <PageHeader title="Proof ledger" lead="Every confirmed contribution is hash-chained. Change one entry and verification points at exactly that entry." />
      {canIssue && <Issue onIssued={() => setTick((t) => t + 1)} />}
      <Chain tick={tick} />
    </>
  );
}

/* ---------------- confirm a contribution ---------------- */

const PEOPLE = [{ id: "p-aarti", label: "Aarti, 16" }];

function Issue({ onIssued }: { onIssued: () => void }) {
  const [person, setPerson] = useState(PEOPLE[0].id);
  const [achievement, setAchievement] = useState("Weekend coding-for-kids drive, Awadh Code Club");
  const [hours, setHours] = useState("6");
  const [skills, setSkills] = useState("Scratch, teaching");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<Error | null>(null);
  const [out, setOut] = useState<IssuedCredential | null>(null);
  const [big, setBig] = useState(false);

  const submit = async () => {
    setBusy(true);
    setErr(null);
    try {
      setOut(
        await api.issueCredential({
          person_id: person,
          achievement,
          hours: hours ? Number(hours) : null,
          skills: skills.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      );
      onIssued();
    } catch (e) {
      const x = e as ApiError;
      setErr(x.status === 500 ? new Error("This exact contribution was already confirmed and signed. Change the description or hours to issue another.") : x);
    } finally {
      setBusy(false);
    }
  };
  const field = "w-full rounded-lg border border-line-strong bg-surface px-3 py-2 font-semibold focus:border-accent";

  return (
    <section className="mb-10">
      <SectionTitle>Confirm a contribution</SectionTitle>
      <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Card className="space-y-4 p-6">
          <label className="block text-sm font-bold text-muted">
            Volunteer
            <select value={person} onChange={(e) => setPerson(e.target.value)} className={cx(field, "mt-1 cursor-pointer")}>
              {PEOPLE.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-bold text-muted">
            What they did
            <input value={achievement} onChange={(e) => setAchievement(e.target.value)} className={cx(field, "mt-1")} />
          </label>
          <div className="grid grid-cols-2 gap-4">
            <label className="block text-sm font-bold text-muted">
              Hours
              <input type="number" min={0} max={500} value={hours} onChange={(e) => setHours(e.target.value)} className={cx(field, "mt-1")} />
            </label>
            <label className="block text-sm font-bold text-muted">
              Skills shown
              <input value={skills} onChange={(e) => setSkills(e.target.value)} className={cx(field, "mt-1")} />
            </label>
          </div>
          <Button onClick={submit} busy={busy} disabled={achievement.trim().length < 3} size="lg">
            <BadgeCheck className="size-5" /> Confirm and issue credential
          </Button>
          {err && <ErrorBox error={err} />}
        </Card>
        {out ? (
          <Card className="rise flex flex-col items-center gap-3 p-6 text-center">
            <Badge tone="accent">
              <BadgeCheck className="size-3.5" /> Signed and added to the ledger as entry #{out.ledger_seq}
            </Badge>
            <button onClick={() => setBig(true)} className="group relative cursor-pointer rounded-lg border border-line bg-white p-3" aria-label="Enlarge QR code">
              <QRCodeSVG value={verifyUrl(out.id)} size={180} level="M" />
              <span className="absolute inset-0 grid place-items-center rounded-lg bg-ink/60 text-white opacity-0 transition-opacity group-hover:opacity-100">
                <Maximize2 className="size-6" />
              </span>
            </button>
            <p className="font-extrabold">Scan to verify</p>
            <p className="break-all font-mono text-[11px] text-faint">{verifyUrl(out.id)}</p>
            <p className="text-xs text-faint">{out.production_key ? "Production issuer key." : "Development issuer key, self-validated, not third-party certified."}</p>
          </Card>
        ) : (
          <Card className="grid place-items-center p-6 text-center text-muted">
            <div>
              <BadgeCheck className="mx-auto mb-2 size-8 text-faint" />
              <p className="font-semibold">The credential and its QR appear here. A judge can scan it on their own phone.</p>
            </div>
          </Card>
        )}
      </div>
      {big && out && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-ink/70 p-6" role="dialog" aria-modal="true" onClick={() => setBig(false)}>
          <div className="rise relative max-w-lg rounded-2xl bg-white p-10 text-center" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setBig(false)} className="absolute right-4 top-4 cursor-pointer rounded-full p-1.5 text-muted hover:bg-paper" aria-label="Close">
              <X className="size-5" />
            </button>
            <QRCodeSVG value={verifyUrl(out.id)} size={340} level="M" className="mx-auto" />
            <p className="mt-6 text-2xl font-extrabold">Scan to verify</p>
            <p className="mt-1 text-muted">{achievement}</p>
            <p className="mt-3 break-all font-mono text-[11px] text-faint">{verifyUrl(out.id)}</p>
          </div>
        </div>
      )}
    </section>
  );
}

/* ---------------- chain + tamper test ---------------- */

function Chain({ tick }: { tick: number }) {
  const { epoch } = useSession();
  const [tamper, setTamper] = useState<number | null>(null);
  const d = useAsync(() => api.ledger(tamper ?? undefined), [epoch, tamper, tick]);

  const data: LedgerView | null = d.data;
  const bad = data?.first_bad_seq ?? null;
  const broken = bad != null;
  // On stage the broken entry is usually below the fold: bring it into view.
  useEffect(() => {
    if (bad != null) document.getElementById(`ledger-${bad}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [bad]);

  return (
    <section>
      <SectionTitle aside={data && <span className="text-sm text-faint">{data.length} entries, showing the latest {data.entries.length}</span>}>Ledger chain</SectionTitle>
      {d.error ? (
        <ErrorBox error={d.error} onRetry={d.reload} />
      ) : !data ? (
        <Spinner />
      ) : (
        <>
          <Card className={cx("mb-4 flex flex-wrap items-center gap-4 p-5", broken ? "border-danger/50 bg-danger-soft" : "border-accent/30 bg-accent-soft/50")}>
            {broken ? <ShieldAlert className="size-8 shrink-0 text-danger" /> : <ShieldCheck className="size-8 shrink-0 text-accent" />}
            <div className="min-w-0 flex-1">
              <p className={cx("text-xl font-extrabold", broken ? "text-danger" : "text-accent-dark")}>{broken ? `Chain broken at entry #${bad}` : "Chain intact"}</p>
              <p className="text-sm text-muted">
                {broken
                  ? `Entry #${bad} no longer hashes to what the next entry committed to. Every entry from #${bad} onward can no longer be trusted.`
                  : data.length === 0
                    ? "The ledger is empty. Confirm a contribution to write the first entry."
                    : "Every entry's hash matches the one the next entry committed to."}
              </p>
              {data.merkle_root && <p className="mt-1 break-all font-mono text-[11px] text-faint">Merkle root {data.merkle_root}</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              {tamper != null ? (
                <Button variant="secondary" onClick={() => setTamper(null)}>
                  <Undo2 className="size-4" /> Restore and re-verify
                </Button>
              ) : (
                <Button
                  variant="secondary"
                  disabled={data.entries.length === 0}
                  onClick={() => setTamper(data.entries[Math.floor(data.entries.length / 2)].seq)}
                >
                  <ShieldAlert className="size-4" /> Tamper test
                </Button>
              )}
            </div>
          </Card>
          {tamper != null && (
            <p className="mb-4 text-sm text-muted">
              Simulating an attacker who edits entry #{tamper}. The database itself refuses edits (a trigger blocks UPDATE and DELETE), so this edits an in-memory copy and re-runs the verifier on it.
            </p>
          )}
          {data.entries.length === 0 ? (
            <Empty title="No entries yet">Entries appear when contributions are confirmed or a model is approved.</Empty>
          ) : (
            <Card className="divide-y divide-line overflow-hidden">
              {[...data.entries].reverse().map((e, i, rows) => {
                const isBad = bad === e.seq;
                const after = broken && bad != null && e.seq > bad;
                const prev = rows[i + 1]; // newest first, so the entry it chains to is the next row
                return (
                  <div key={e.seq} id={`ledger-${e.seq}`} className={cx("flex flex-wrap items-center gap-x-5 gap-y-1 px-6 py-3.5 transition-colors", isBad && "bg-danger-soft", after && "bg-warn-soft/60")}>
                    <span className={cx("grid size-9 shrink-0 place-items-center rounded-lg font-mono text-sm font-bold ring-1 ring-inset", isBad ? "bg-danger text-white ring-danger" : "bg-paper text-muted ring-line")}>{e.seq}</span>
                    <div className="min-w-0 flex-1 basis-48">
                      <p className={cx("font-bold", isBad && "text-danger")}>{kindLabel(e.kind)}</p>
                      <p className="flex items-center gap-1.5 font-mono text-xs text-muted" title={e.entry_hash}>
                        {prev && <Link2 className="size-3 text-faint" />} {short(e.entry_hash)}
                        {prev && <span className="text-faint">chained to #{prev.seq}</span>}
                      </p>
                    </div>
                    {isBad && <Badge tone="danger">tampered: hash mismatch</Badge>}
                    {after && <Badge tone="warn">untrusted after the break</Badge>}
                    {!isBad && !after && <Badge tone="accent">verified</Badge>}
                    {tamper == null && (
                      <button onClick={() => setTamper(e.seq)} className="cursor-pointer text-xs font-semibold text-faint underline hover:text-danger">
                        tamper
                      </button>
                    )}
                  </div>
                );
              })}
            </Card>
          )}
        </>
      )}
    </section>
  );
}
