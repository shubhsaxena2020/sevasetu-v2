import { Link } from "react-router-dom";
import { ArrowRight, Hourglass } from "lucide-react";
import { api } from "../../lib/api";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { dateText, STATE_LABEL } from "../../lib/format";
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner } from "../../components/ui";

const TONE: Record<string, "accent" | "warn" | "danger" | "neutral" | "info"> = {
  submitted: "info",
  viewed: "info",
  shortlisted: "accent",
  advanced: "accent",
  offered: "accent",
  accepted: "accent",
  held: "warn",
  needs_approval: "warn",
  declined: "danger",
};

export default function Applications() {
  const { epoch } = useSession();
  const apps = useAsync(() => api.applications(), [epoch]);
  return (
    <>
      <PageHeader title="Applications" lead="Everything you or your agent sent, and where each one stands. When a poster decides, the coach opens and shows you exactly why." />
      {apps.error ? (
        <ErrorBox error={apps.error} onRetry={apps.reload} />
      ) : !apps.data ? (
        <Spinner />
      ) : apps.data.length === 0 ? (
        <Empty title="No applications yet">Find something in Opportunities, or run your agent.</Empty>
      ) : (
        <Card className="divide-y divide-line">
          {apps.data.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 px-6 py-5">
              <div className="min-w-0 flex-1">
                <p className="truncate text-lg font-bold">{a.title ?? a.opportunity_id}</p>
                <p className="mt-0.5 text-sm text-muted">
                  Sent {dateText(a.created_at)} &middot; {a.mode === "manual" ? "by you" : "by your agent"}
                  {a.mandate_version != null && ` under mandate v${a.mandate_version}`}
                </p>
              </div>
              <Badge tone={TONE[a.state] ?? "neutral"}>{STATE_LABEL[a.state] ?? a.state}</Badge>
              <Link to={`/applications/${encodeURIComponent(a.id)}/tailor`} className="text-sm font-semibold text-accent hover:underline">
                Tailored pack
              </Link>
              {a.coach_available ? (
                <Link to={`/applications/${encodeURIComponent(a.id)}/coach`} className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-dark">
                  Why not selected? <ArrowRight className="size-4" />
                </Link>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-sm text-faint" title="The coach opens once the poster has made a decision">
                  <Hourglass className="size-4" /> Coach opens after a decision
                </span>
              )}
            </div>
          ))}
        </Card>
      )}
    </>
  );
}
