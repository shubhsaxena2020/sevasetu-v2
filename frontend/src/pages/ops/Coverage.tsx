// Coverage gaps: where young people are many and open postings are few. No map, no network: a ranked
// table and a plain SVG bar chart. Areas with fewer than `min_people` seekers are hidden by the API.
import { apiX, type CoverageRow } from "../../lib/apiExtra";
import { useAsync } from "../../lib/useAsync";
import { useSession } from "../../lib/session";
import { Badge, Card, Empty, ErrorBox, PageHeader, SectionTitle, Spinner, Stat } from "../../components/ui";

const CAP = 100; // chart scale: 100 postings per 100 seekers; longer bars are clipped and marked

function Chart({ rows, gapBelow }: { rows: CoverageRow[]; gapBelow: number }) {
  const rowH = 24, left = 190, right = 80, w = 720, top = 8;
  const plot = w - left - right;
  const h = top + rows.length * rowH + 28;
  const x = (v: number) => left + (Math.min(v, CAP) / CAP) * plot;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label="Open postings per 100 seekers, by area, lowest first">
      {rows.map((r, i) => {
        const y = top + i * rowH;
        return (
          <g key={r.area}>
            <text x={left - 8} y={y + 15} textAnchor="end" className="fill-ink text-[12px]">
              {r.area}
            </text>
            <rect x={left} y={y + 3} width={plot} height={rowH - 8} rx={3} className="fill-paper" />
            <rect x={left} y={y + 3} width={Math.max(x(r.opps_per_100_seekers) - left, r.opps_per_100_seekers > 0 ? 2 : 0)} height={rowH - 8} rx={3} className={r.flag === "gap" ? "fill-warn" : "fill-accent"} />
            <text x={left + plot + 6} y={y + 15} className="fill-muted text-[11px]">
              {r.opps_per_100_seekers > CAP ? `${CAP}+` : r.opps_per_100_seekers} ({r.opportunities}/{r.seekers})
            </text>
          </g>
        );
      })}
      <line x1={x(gapBelow)} x2={x(gapBelow)} y1={top} y2={top + rows.length * rowH} className="stroke-danger" strokeDasharray="4 3" />
      <text x={x(gapBelow)} y={h - 8} textAnchor="middle" className="fill-danger text-[11px]">
        gap line: {gapBelow} per 100
      </text>
      <text x={left} y={h - 8} className="fill-muted text-[11px]">
        0
      </text>
      <text x={left + plot} y={h - 8} textAnchor="end" className="fill-muted text-[11px]">
        {CAP}+ open postings per 100 seekers
      </text>
    </svg>
  );
}

export default function Coverage() {
  const { epoch } = useSession();
  const d = useAsync(() => apiX.coverage(), [epoch]);
  if (d.error) return <ErrorBox error={d.error} onRetry={d.reload} />;
  if (!d.data) return <Spinner label="Counting seekers and postings" />;
  const c = d.data;

  return (
    <>
      <PageHeader
        title="Coverage gaps"
        lead={`Where many young people are looking and few postings are open. Areas with fewer than ${c.min_people} seekers are hidden so nobody can be picked out.`}
      />
      <p className="-mt-4 mb-6 text-sm text-muted">{c.label}</p>

      <Card className="mb-8 grid grid-cols-2 gap-8 p-8 md:grid-cols-4">
        <Stat value={c.areas_shown} label={`Areas with ${c.min_people}+ seekers`} />
        <Stat value={c.gaps} label={`Flagged: under ${c.gap_below} postings per 100 seekers`} tone="warn" />
        <Stat value={c.remote_opportunities} label="Remote postings (counted separately)" tone="accent" />
        <Stat value={c.areas_suppressed} label={`Areas hidden (under ${c.min_people} seekers)`} />
      </Card>

      {c.rows.length === 0 ? (
        <Empty title="No area has enough seekers to show">Areas with fewer than {c.min_people} seekers are never listed.</Empty>
      ) : (
        <>
          <section className="mb-10">
            <SectionTitle>Open postings per 100 seekers, lowest first</SectionTitle>
            <Card className="p-6">
              <Chart rows={c.rows} gapBelow={c.gap_below} />
            </Card>
          </section>

          <section className="mb-10">
            <SectionTitle>Ranked table</SectionTitle>
            <Card className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line text-muted">
                  <tr>
                    <th className="px-4 py-3">#</th>
                    <th className="px-4 py-3">Area</th>
                    <th className="px-4 py-3 text-right">Seekers</th>
                    <th className="px-4 py-3 text-right">Open postings in the area</th>
                    <th className="px-4 py-3 text-right">Per 100 seekers</th>
                    <th className="px-4 py-3">Flag</th>
                  </tr>
                </thead>
                <tbody>
                  {c.rows.map((r, i) => (
                    <tr key={r.area} className="border-b border-line last:border-0">
                      <td className="px-4 py-2 tabular-nums text-muted">{i + 1}</td>
                      <td className="px-4 py-2 font-semibold">{r.area}</td>
                      <td className="px-4 py-2 text-right tabular-nums">{r.seekers}</td>
                      <td className="px-4 py-2 text-right tabular-nums">{r.opportunities}</td>
                      <td className="px-4 py-2 text-right tabular-nums">{r.opps_per_100_seekers}</td>
                      <td className="px-4 py-2">{r.flag === "gap" ? <Badge tone="warn">Gap</Badge> : <Badge tone="accent">Covered</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </section>
        </>
      )}

      <section className="max-w-3xl space-y-2 text-sm text-muted">
        <p>
          Read this carefully. Seekers are placed by district and postings by the city they name, matched by name with a short list of spelling fixes. A district with
          no matching posting shows 0 here; it may still have postings under a name we could not match.
        </p>
        <p>
          Outside this table: {c.remote_opportunities} remote postings (open to everyone, never added to an area), {c.unplaced_onsite_opportunities} on-site postings that do
          not name a place, and {c.seekers_in_suppressed_areas} of {c.seekers_total} seekers who live in areas too small to show.
        </p>
      </section>
    </>
  );
}
