// The parent's one-time link (public, phone friendly): a one-screen summary, Aadhaar QR checks for the
// parent and the teen, then approve or decline. After approval the same link withdraws consent.
import { useState } from "react";
import { useParams } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import { CheckCircle2, FlaskConical, QrCode, ShieldCheck, ShieldOff, XCircle } from "lucide-react";
import { BRAND } from "../lib/brand";
import { apiX, errText, type ConsentDecision } from "../lib/apiExtra";
import { useAsync } from "../lib/useAsync";
import { Badge, Button, Card, cx, ErrorBox, Spinner } from "../components/ui";

const teenDobFromHash = () => /teen-dob=(\d{4}-\d{2}-\d{2})/.exec(window.location.hash)?.[1] ?? "";
const storeKey = (t: string) => `consent.result.${t.slice(0, 12)}`;

function TestData() {
  return (
    <Badge tone="warn" title="Signed with our own demo key, not by UIDAI">
      <FlaskConical className="size-3" /> TEST DATA
    </Badge>
  );
}

export default function Consent() {
  const { token = "" } = useParams();
  const s = useAsync(() => apiX.consentSummary(token), [token]);
  const [done, setDone] = useState<ConsentDecision | null>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(storeKey(token)) ?? "null");
    } catch {
      return null;
    }
  });
  const [status, setStatus] = useState<string | null>(null);
  const cur = status ?? s.data?.status;

  return (
    <div className="mx-auto min-h-full max-w-xl px-5 py-10">
      <p className="mb-6 text-center text-sm font-bold uppercase tracking-wider text-faint">{BRAND}</p>
      {s.loading ? (
        <Spinner label="Opening your link" />
      ) : s.error ? (
        <ErrorBox error={new Error(s.error.message === "link not recognised" ? "This link is not recognised. Ask your child to send a new one." : s.error.message)} />
      ) : (
        s.data && (
          <Card className="rise p-7">
            {cur === "pending" ? (
              <Pending
                token={token}
                age={s.data.teen_age}
                text={s.data.text}
                onDone={(r) => {
                  setStatus(r.status);
                  if (r.status === "approved") {
                    setDone(r);
                    sessionStorage.setItem(storeKey(token), JSON.stringify(r));
                  }
                }}
              />
            ) : cur === "approved" ? (
              <Approved token={token} rec={done} onWithdrawn={() => setStatus("withdrawn")} />
            ) : (
              <Closed status={cur ?? ""} />
            )}
          </Card>
        )
      )}
    </div>
  );
}

function Pending({ token, age, text, onDone }: { token: string; age: number; text: string; onDone: (r: ConsentDecision) => void }) {
  const [parentQr, setParentQr] = useState<string | null>(null);
  const [teenQr, setTeenQr] = useState<string | null>(null);
  const [teenDob, setTeenDob] = useState(teenDobFromHash());
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function gen(who: "parent" | "teen") {
    setErr(null);
    setBusy(who);
    try {
      const r =
        who === "parent"
          ? await apiX.demoQr("Sunita Verma", "1982-06-15", "2345 6789 4821")
          : await apiX.demoQr("Child of Sunita Verma", teenDob, "5678 9012 7305");
      (who === "parent" ? setParentQr : setTeenQr)(r.qr);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(null);
    }
  }
  async function decide(d: "approve" | "decline") {
    setErr(null);
    setBusy(d);
    try {
      onDone(await apiX.decide(token, d, parentQr ?? undefined, teenQr ?? undefined));
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <h1 className="text-3xl font-extrabold leading-tight tracking-tight">Your child ({age}) is asking you to approve their account</h1>
      <p className="mt-3 rounded-xl bg-paper p-4 leading-relaxed text-ink">{text}</p>

      <h2 className="mt-7 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-muted">
        <QrCode className="size-4" /> Check your identity <TestData />
      </h2>
      <p className="mt-1 text-sm text-muted">We read the name, date of birth and last 4 digits from each Aadhaar QR and keep only the masked number. The full number is never stored.</p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <QrBox title="Your Aadhaar QR" qr={parentQr} busy={busy === "parent"} onGen={() => gen("parent")} />
        <QrBox title="Your child's Aadhaar QR" qr={teenQr} busy={busy === "teen"} onGen={() => gen("teen")} disabled={!teenDob} />
      </div>
      <label className="mt-3 block text-xs font-semibold text-muted">
        Demo only: child&apos;s date of birth for the test QR
        <input type="date" value={teenDob} onChange={(e) => setTeenDob(e.target.value)} className="ml-2 rounded border border-line-strong bg-surface px-2 py-1 text-sm" />
      </label>

      {err && (
        <p className="mt-4 rounded-lg bg-danger-soft p-3 text-sm font-semibold text-danger" role="alert">
          {err}
        </p>
      )}
      <div className="mt-7 flex flex-wrap gap-3">
        <Button size="lg" className="flex-1" disabled={!parentQr || !teenQr} busy={busy === "approve"} onClick={() => decide("approve")}>
          <CheckCircle2 className="size-5" /> Yes, I approve
        </Button>
        <Button size="lg" variant="secondary" busy={busy === "decline"} onClick={() => decide("decline")}>
          No
        </Button>
      </div>
      <p className="mt-4 text-xs text-faint">We save your email, the time, your device details, the wording above and the check results as proof, and its fingerprint goes into a tamper-evident ledger.</p>
    </>
  );
}

function QrBox({ title, qr, busy, onGen, disabled }: { title: string; qr: string | null; busy: boolean; onGen: () => void; disabled?: boolean }) {
  return (
    <div className={cx("rounded-xl border p-4 text-center", qr ? "border-accent/40 bg-accent-soft/50" : "border-line bg-paper/60")}>
      <p className="text-sm font-bold">{title}</p>
      <div className="mx-auto mt-3 grid size-28 place-items-center rounded-lg bg-white ring-1 ring-line">
        {qr ? <QRCodeSVG value={qr.slice(0, 1500)} size={104} /> : <QrCode className="size-10 text-faint" />}
      </div>
      {qr ? (
        <p className="mt-2 flex items-center justify-center gap-1.5 text-sm font-semibold text-accent-dark">
          <CheckCircle2 className="size-4" /> Scanned <TestData />
        </p>
      ) : (
        <Button className="mt-3" size="sm" variant="secondary" busy={busy} disabled={disabled} onClick={onGen}>
          Use a test QR
        </Button>
      )}
    </div>
  );
}

function Approved({ token, rec, onWithdrawn }: { token: string; rec: ConsentDecision | null; onWithdrawn: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <>
      <p className="flex items-center gap-2 text-3xl font-extrabold tracking-tight">
        <ShieldCheck className="size-8 text-accent" /> Approved
      </p>
      <p className="mt-2 text-muted">Your child now has the same access as an adult. Thank you.</p>
      <div className="mt-6 rounded-xl bg-paper p-5">
        <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-faint">
          Stored record <TestData />
        </p>
        <dl className="mt-3 space-y-2 text-sm">
          <Row k="Parent Aadhaar" v={rec?.parent_check?.masked_number ?? "stored masked only"} mono />
          <Row k="Child Aadhaar" v={rec?.teen_check?.masked_number ?? "stored masked only"} mono />
          <Row k="Ledger entry" v={rec?.ledger_seq != null ? `#${rec.ledger_seq}` : "recorded"} />
          <Row k="Full number kept" v="Never" />
        </dl>
      </div>
      <div className="mt-6 border-t border-line pt-5">
        <p className="text-sm text-muted">Changed your mind? You can withdraw as easily as you approved. Your child&apos;s account freezes at once.</p>
        {err && <p className="mt-2 text-sm text-danger">{err}</p>}
        <Button
          className="mt-3"
          variant="secondary"
          busy={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await apiX.withdraw(token);
              onWithdrawn();
            } catch (e) {
              setErr(errText(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          <ShieldOff className="size-4" /> Withdraw my approval
        </Button>
      </div>
    </>
  );
}

function Row({ k, v, mono }: { k: string; v: string; mono?: boolean }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-muted">{k}</dt>
      <dd className={cx("font-bold", mono && "font-mono tracking-wide")}>{v}</dd>
    </div>
  );
}

function Closed({ status }: { status: string }) {
  const text = { declined: "You said no. Nothing was approved.", withdrawn: "Approval withdrawn. Your child's account is frozen and they cannot apply." }[status] ?? `This request is ${status}.`;
  return (
    <div className="text-center">
      <XCircle className="mx-auto size-14 text-faint" />
      <h1 className="mt-3 text-2xl font-extrabold capitalize">{status}</h1>
      <p className="mt-1 text-muted">{text}</p>
    </div>
  );
}
