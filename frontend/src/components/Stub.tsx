import { PageHeader, Empty } from "./ui";

/** Placeholder for a page another agent builds later. Replace the element in routes.tsx. */
export default function Stub({ title, lead, endpoints }: { title: string; lead: string; endpoints: string[] }) {
  return (
    <>
      <PageHeader title={title} lead={lead} />
      <Empty title="This screen is being built">
        <p>It will use these API routes:</p>
        <ul className="mt-2 font-mono text-sm text-ink">
          {endpoints.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      </Empty>
    </>
  );
}
