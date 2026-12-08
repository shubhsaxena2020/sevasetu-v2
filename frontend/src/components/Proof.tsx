// Small shared pieces for the tailor / trap / resume-lab screens.
import { BadgeCheck, FileText, Gauge, UserRound } from "lucide-react";
import type { FactSource } from "../lib/api";
import type { Budget } from "../lib/apiExtra";
import { Badge } from "./ui";

export const SOURCE_LABEL: Record<FactSource, string> = {
  verified_credential: "Verified",
  document: "Document",
  self_claim: "Self-claim",
};

/** verified / document / self-claim badge, one look everywhere */
export function SourceBadge({ source }: { source: FactSource }) {
  if (source === "verified_credential")
    return (
      <Badge tone="accent" title="Backed by a signed credential from an organiser">
        <BadgeCheck className="size-3" /> Verified
      </Badge>
    );
  if (source === "document")
    return (
      <Badge tone="info" title="Backed by a document you uploaded">
        <FileText className="size-3" /> Document
      </Badge>
    );
  return (
    <Badge tone="neutral" title="You said it; nobody has checked it yet">
      <UserRound className="size-3" /> Self-claim
    </Badge>
  );
}

/** "tokens · ms · ₹" so the cost of every AI step is visible */
export function BudgetChip({ b }: { b: Budget }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full bg-paper px-3 py-1 text-xs font-semibold tabular-nums text-muted ring-1 ring-inset ring-line-strong"
      title={`${b.path === "llm" ? "Model call" : "Rule-based path, no model call"}${b.cached ? " (replayed from cache)" : ""}`}
    >
      <Gauge className="size-3.5" />
      {b.tokens.toLocaleString("en-IN")} tokens &middot; {b.latency_ms.toLocaleString("en-IN")} ms &middot; ₹{b.cost_inr.toFixed(2)}
    </span>
  );
}
