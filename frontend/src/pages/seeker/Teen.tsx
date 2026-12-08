// Teen side of parent approval (ages 15-17): ask a parent, wait, then unlock. Updates live when the parent decides.
import { useEffect, useState } from "react";
import { CheckCircle2, Copy, ExternalLink, Hourglass, Lock, Mail, ShieldCheck, ShieldOff } from "lucide-react";
import { api } from "../../lib/api";
import { apiX, errText, type ConsentCreated } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Button, Card, ErrorBox, PageHeader, SectionTitle, Spinner } from "../../components/ui";

const KEY = "consent.link";

interface StoredLink {
  person: string;
  consent_id: string;
  url: string;
}
const loadLink = (): StoredLink | null => {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null");
  } catch {
    return null;
  }
};

export default function Teen() {
  const { epoch, persona } = useSession();
  const me = useAsync(() => api.me(), [epoch]);
  const [link, setLink] = useState<StoredLink | null>(loadLink);
  const status = me.data?.consent?.status;
  const mine = link && link.person === persona.sub ? link : null;
  // /me answers 500 while a freshly requested consent has no evidence yet (backend bug, see report):
  // we know the request went through, so keep showing the waiting state and keep trying
  const stuck = !!me.error && !!mine;

  // while we wait, look again every few seconds so the page flips the moment the parent decides
  useEffect(() => {
    if (status !== "pending" && status !== "approved" && !stuck) return;
    const t = setInterval(me.reload, 3000);
    return () => clearInterval(t);
  }, [status, stuck, me.reload]);

  return (
    <>
      <PageHeader
        title="Parent approval"
        lead="You are under 18, so a parent or guardian approves once. After that you have the same access as an adult. They can take it back any time."
      />
      {stuck ? (
        <Waiting link={mine} onNew={(l) => setLink(l)} age={null} personSub={persona.sub} dob={persona.dob} />
      ) : me.error ? (
        <ErrorBox error={me.error} onRetry={me.reload} />
      ) : !me.data ? (
        <Spinner />
      ) : me.data.age >= 18 ? (
        <Card className="p-8">
          <p className="flex items-center gap-2 text-lg font-bold">
            <CheckCircle2 className="size-6 text-accent" /> You are {me.data.age}. No parent approval needed.
          </p>
          <p className="mt-1 text-muted">Switch to a teen persona in the sidebar to see this flow.</p>
        </Card>
      ) : status === "approved" ? (
        <Approved id={me.data.consent!.id} />
      ) : status === "pending" ? (
        <Waiting link={mine} onNew={(l) => setLink(l)} age={me.data.age} personSub={persona.sub} dob={persona.dob} />
      ) : (
        <Ask
          status={status}
          onSent={(l) => {
            setLink(l);
            me.reload();
          }}
          personSub={persona.sub}
          dob={persona.dob}
        />
      )}
    </>
  );
}

function Locked() {
  return (
    <Card className="p-6">
      <SectionTitle>While you wait</SectionTitle>
      <ul className="space-y-2.5 text-sm">
        <li className="flex items-center gap-2.5">
          <CheckCircle2 className="size-4 text-accent" /> Browse every opportunity and build your profile
        </li>
        <li className="flex items-center gap-2.5 text-muted">
          <Lock className="size-4" /> You cannot apply yet, and your agent cannot apply for you
        </li>
        <li className="flex items-center gap-2.5 text-muted">
          <Lock className="size-4" /> Posters cannot see your profile
        </li>
      </ul>
    </Card>
  );
}

function parentUrl(token: string, dob?: string) {
  return `${window.location.origin}/consent/${token}${dob ? `#teen-dob=${dob}` : ""}`;
}

function Ask({ status, onSent, personSub, dob }: { status?: string; onSent: (l: StoredLink) => void; personSub: string; dob?: string }) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function send() {
    setBusy(true);
    setErr(null);
    try {
      const c: ConsentCreated = await apiX.requestConsent(email.trim());
      const l: StoredLink = { person: personSub, consent_id: c.consent_id, url: parentUrl(c.token, dob) };
      sessionStorage.setItem(KEY, JSON.stringify(l));
      onSent(l);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <Card className="p-8">
        {(status === "declined" || status === "withdrawn") && (
          <div className="mb-5 flex items-start gap-3 rounded-lg bg-warn-soft p-4 text-warn">
            <ShieldOff className="mt-0.5 size-5 shrink-0" />
            <p className="text-sm font-semibold">{status === "declined" ? "Your parent said no." : "Your parent withdrew approval. Your account is frozen."} You can send a new request.</p>
          </div>
        )}
        <h2 className="text-2xl font-extrabold tracking-tight">Ask a parent to approve</h2>
        <p className="mt-1 text-muted">We send them a private one-time link. They read a one-screen summary, verify with their Aadhaar QR, and tap approve.</p>
        <label className="mt-6 block text-sm font-semibold">
          Parent or guardian email
          <div className="mt-1.5 flex items-center gap-2 rounded-lg border border-line-strong bg-surface px-3 focus-within:ring-2 focus-within:ring-accent">
            <Mail className="size-4 text-faint" />
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" placeholder="parent@example.com" className="w-full bg-transparent py-3 outline-none" />
          </div>
        </label>
        {err && <p className="mt-2 text-sm text-danger">{err}</p>}
        <Button className="mt-5" size="lg" busy={busy} disabled={!/.+@.+\..+/.test(email)} onClick={send}>
          Send approval request
        </Button>
      </Card>
      <Locked />
    </div>
  );
}

function Waiting({ link, onNew, age, personSub, dob }: { link: StoredLink | null; onNew: (l: StoredLink) => void; age: number | null; personSub: string; dob?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <Card className="p-8">
        <div className="flex items-center gap-3">
          <div className="grid size-12 place-items-center rounded-full bg-warn-soft text-warn">
            <Hourglass className="size-6" />
          </div>
          <div>
            <Badge tone="warn">Waiting for parent</Badge>
            <h2 className="mt-1 text-2xl font-extrabold tracking-tight">Your account unlocks when a parent approves</h2>
          </div>
        </div>
        <p className="mt-4 text-muted">{age != null && `You are ${age}. `}This page checks every few seconds and will switch to approved on its own.</p>
        {link ? (
          <div className="mt-6 rounded-xl bg-paper p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-faint">Demo: email is not wired, so here is the one-time link</p>
            <p className="mt-1.5 break-all font-mono text-sm">{link.url}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  void navigator.clipboard.writeText(link.url);
                  setCopied(true);
                }}
              >
                <Copy className="size-4" /> {copied ? "Copied" : "Copy link"}
              </Button>
              <a href={link.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-white hover:bg-accent-dark">
                Open as the parent <ExternalLink className="size-4" />
              </a>
            </div>
          </div>
        ) : (
          <ResendInline personSub={personSub} dob={dob} onNew={onNew} />
        )}
      </Card>
      <Locked />
    </div>
  );
}

/** a request was sent earlier (in another session) so we no longer hold its link: offer to send a fresh one */
function ResendInline({ personSub, dob, onNew }: { personSub: string; dob?: string; onNew: (l: StoredLink) => void }) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="mt-6 rounded-xl bg-paper p-4">
      <p className="text-sm font-semibold">The earlier link was sent to your parent&apos;s inbox. Lost it? Send a fresh one.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" placeholder="parent@example.com" className="min-w-0 flex-1 rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm" />
        <Button
          size="sm"
          busy={busy}
          disabled={!/.+@.+\..+/.test(email)}
          onClick={async () => {
            setBusy(true);
            setErr(null);
            try {
              const c = await apiX.requestConsent(email.trim());
              const l = { person: personSub, consent_id: c.consent_id, url: parentUrl(c.token, dob) };
              sessionStorage.setItem(KEY, JSON.stringify(l));
              onNew(l);
            } catch (e) {
              setErr(errText(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          Send a new link
        </Button>
      </div>
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </div>
  );
}

function Approved({ id }: { id: string }) {
  return (
    <Card className="rise p-8">
      <p className="flex items-center gap-2 text-2xl font-extrabold tracking-tight">
        <ShieldCheck className="size-7 text-accent" /> Approved
      </p>
      <p className="mt-1 max-w-xl text-muted">Your parent said yes. You now have the same access as an adult: applying, your agent, the coach, teams and credentials. Hazardous work and 18+ postings stay blocked.</p>
      <p className="mt-4 text-sm text-faint">Consent record {id}. Your parent can withdraw at any time from their link, which freezes applying.</p>
    </Card>
  );
}
