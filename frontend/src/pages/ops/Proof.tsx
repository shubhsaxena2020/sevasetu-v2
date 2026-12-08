import Stub from "../../components/Stub";

// EXTENSION POINT: proof ledger and live tamper test.
export default function Proof() {
  return <Stub title="Proof ledger" lead="Every confirmed contribution is hash-chained. Tamper with one entry and it turns red." endpoints={["GET /ledger/verify?tamper_seq=", "POST /credentials", "POST /verify/credential"]} />;
}
