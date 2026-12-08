import Stub from "../../components/Stub";

// EXTENSION POINT: Gate Room (model A vs baseline, fairness gate blocks model B).
// No backend endpoint exists yet; mock behind a clearly named function in lib/api.ts when building it.
export default function GateRoom() {
  return <Stub title="Gate Room" lead="A new model goes live only if it passes the offline evaluation, the fairness gate and a human." endpoints={["(no endpoint yet)"]} />;
}
