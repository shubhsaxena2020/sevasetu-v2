import { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { BadgeCheck, FileText, Maximize2, MessageSquareQuote, X } from "lucide-react";
import { api, type Credential, type Fact, type FactSource, type Verification } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { dateText } from "../../lib/format";
import { Badge, Card, Empty, ErrorBox, PageHeader, SectionTitle, Spinner, Stat } from "../../components/ui";

const PUBLIC_BASE: string = (import.meta.env.VITE_PUBLIC_URL as string | undefined) || window.location.origin;
export const verifyUrl = (id: string) => `${PUBLIC_BASE}/verify/credential/${id}`;

interface Loaded {
  me: Awaited<ReturnType<typeof api.me>>;
  creds: { c: Credential; v: Verification | null }[];
}

async function load(): Promise<Loaded> {
  const me = await api.me();
  const creds = await Promise.all(
    me.credentials.map(async (id) => ({ c: await api.credential(id), v: await api.verifyCredential(id).catch(() => null) })),
  );
  return { me, creds };
}

export default function Passport() {
  const { epoch } = useSession();
  const d = useAsync(load, [epoch]);
  const [big, setBig] = useState<Credential | null>(null);

  if (d.error) return <ErrorBox error={d.error} onRetry={d.reload} />;
  if (!d.data) return <Spinner />;
  const { me, creds } = d.data;
  const by = (s: FactSource) => me.facts.filter((f) => f.source === s);
  const hours = creds.reduce((a, x) => a + (x.c.credentialSubject.claims.hours ?? 0), 0);
  const verified = by("verified_credential");

  return (
    <>
      <PageHeader title="Passport" lead="Your proof. The agent can only cite what is verified here, so every line on a resume it writes can be traced back to something real." />
      <Card className="mb-10 grid grid-cols-2 gap-8 p-8 md:grid-cols-4">
        <Stat value={creds.length} label="Signed credentials" tone="accent" />
        <Stat value={hours} label="Verified hours" tone="accent" />
        <Stat value={verified.length} label="Verified facts" />
        <Stat value={by("self_claim").length} label="Self-claimed (unverified)" />
      </Card>

      <section className="mb-10">
        <SectionTitle>Credentials</SectionTitle>
        {creds.length === 0 ? (
          <Empty title="No credentials yet">When an organiser confirms your contribution, a signed credential appears here, with a QR anyone can scan to check it.</Empty>
        ) : (
          <div className="grid gap-5 md:grid-cols-2">
            {creds.map(({ c, v }) => (
              <Card key={c.id} className="rise flex gap-5 p-6">
                <button onClick={() => setBig(c)} className="group relative h-fit shrink-0 cursor-pointer rounded-lg border border-line bg-white p-2" aria-label="Enlarge QR code">
                  <QRCodeSVG value={verifyUrl(c.id)} size={116} level="M" />
                  <span className="absolute inset-0 grid place-items-center rounded-lg bg-ink/60 text-white opacity-0 transition-opacity group-hover:opacity-100">
                    <Maximize2 className="size-6" />
                  </span>
                </button>
                <div className="min-w-0">
                  <Badge tone={v?.valid_signature && !v.revoked ? "accent" : "danger"}>
                    <BadgeCheck className="size-3.5" /> {v?.valid_signature && !v.revoked ? "Signature verified" : "Not verified"}
                  </Badge>
                  <h3 className="mt-2 text-lg font-bold leading-snug">{c.credentialSubject.claims.achievement}</h3>
                  <p className="mt-1 text-sm text-muted">
                    {c.credentialSubject.claims.hours ? `${c.credentialSubject.claims.hours} hours · ` : ""}Issued {dateText(c.validFrom)}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {c.credentialSubject.claims.skills?.map((s) => (
                      <Badge key={s}>{s}</Badge>
                    ))}
                  </div>
                  <p className="mt-3 text-xs text-faint">{v?.assurance}</p>
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>

      <FactGroup title="Verified facts" icon={<BadgeCheck className="size-5 text-accent" />} note="Backed by a signed credential. The ranker counts these in full." facts={verified} tone="accent" />
      <FactGroup title="From your documents" icon={<FileText className="size-5 text-info" />} note="Read from an uploaded document. Counted, at a lower weight." facts={by("document")} tone="info" />
      <FactGroup title="Self-claimed" icon={<MessageSquareQuote className="size-5 text-warn" />} note="Things you told us. Never used as proof, and the agent will not write them as fact." facts={by("self_claim")} tone="warn" />

      {big && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-ink/70 p-6" role="dialog" aria-modal="true" onClick={() => setBig(null)}>
          <div className="rise relative max-w-lg rounded-2xl bg-white p-10 text-center" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setBig(null)} className="absolute right-4 top-4 cursor-pointer rounded-full p-1.5 text-muted hover:bg-paper" aria-label="Close">
              <X className="size-5" />
            </button>
            <QRCodeSVG value={verifyUrl(big.id)} size={340} level="M" className="mx-auto" />
            <p className="mt-6 text-2xl font-extrabold">Scan to verify</p>
            <p className="mt-1 text-muted">{big.credentialSubject.claims.achievement}</p>
            <p className="mt-3 break-all font-mono text-[11px] text-faint">{verifyUrl(big.id)}</p>
          </div>
        </div>
      )}
    </>
  );
}

function FactGroup({ title, icon, note, facts, tone }: { title: string; icon: React.ReactNode; note: string; facts: Fact[]; tone: "accent" | "info" | "warn" }) {
  if (facts.length === 0) return null;
  return (
    <section className="mb-8">
      <SectionTitle>{title}</SectionTitle>
      <p className="-mt-1 mb-3 text-sm text-muted">{note}</p>
      <Card className="divide-y divide-line">
        {facts.map((f) => (
          <div key={f.id} className="flex items-center gap-4 px-6 py-4">
            {icon}
            <p className="min-w-0 flex-1 font-semibold">{f.value}</p>
            <Badge tone={tone}>{f.kind}</Badge>
            <span className="w-24 text-right text-sm text-muted" title="How sure the system is that this fact was read correctly">
              {Math.round(f.confidence * 100)}% sure
            </span>
          </div>
        ))}
      </Card>
    </section>
  );
}
