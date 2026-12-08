// Public credential check, the target of the credential QR. Works without signing in, on a phone.
import { useParams } from "react-router-dom";
import { CheckCircle2, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { BRAND } from "../lib/brand";
import { useAsync } from "../lib/useAsync";
import { Badge, Card, ErrorBox, Spinner } from "../components/ui";
import { dateText } from "../lib/format";

export default function Verify() {
  const { id = "" } = useParams();
  const v = useAsync(() => Promise.all([api.verifyCredential(id), api.credential(id)]), [id]);
  const ok = v.data && v.data[0].valid_signature && !v.data[0].revoked;
  return (
    <div className="mx-auto flex min-h-full max-w-lg flex-col justify-center px-5 py-10">
      <p className="mb-6 text-center text-sm font-bold uppercase tracking-wider text-faint">{BRAND}</p>
      {v.loading ? (
        <Spinner label="Checking signature" />
      ) : v.error ? (
        <ErrorBox error={v.error} />
      ) : (
        v.data && (
          <Card className="rise p-7 text-center">
            {ok ? <CheckCircle2 className="mx-auto size-16 text-accent" /> : <XCircle className="mx-auto size-16 text-danger" />}
            <h1 className="mt-3 text-4xl font-extrabold tracking-tight">{ok ? "Verified" : "Not valid"}</h1>
            <p className="mt-1 text-muted">{ok ? "The signature checks out and the credential is in our ledger." : v.data[0].revoked ? "This credential was revoked." : "The signature does not match."}</p>
            <div className="mt-6 rounded-xl bg-paper p-4 text-left">
              <p className="text-lg font-bold">{v.data[1].credentialSubject.claims.achievement}</p>
              <p className="mt-1 text-sm text-muted">
                {v.data[1].credentialSubject.claims.hours ? `${v.data[1].credentialSubject.claims.hours} hours · ` : ""}Issued {dateText(v.data[1].validFrom)}
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {v.data[1].credentialSubject.claims.skills?.map((s) => (
                  <Badge key={s}>{s}</Badge>
                ))}
              </div>
            </div>
            <dl className="mt-5 grid grid-cols-2 gap-3 text-left text-sm">
              <div>
                <dt className="text-faint">Issuer</dt>
                <dd className="break-all font-semibold">{v.data[0].issuer}</dd>
              </div>
              <div>
                <dt className="text-faint">Ledger entry</dt>
                <dd className="font-semibold">{v.data[0].in_ledger_seq != null ? `#${v.data[0].in_ledger_seq}` : "none"}</dd>
              </div>
            </dl>
            <p className="mt-5 text-xs text-faint">{v.data[0].assurance} ({v.data[0].issuer_key_kind} key)</p>
          </Card>
        )
      )}
    </div>
  );
}
