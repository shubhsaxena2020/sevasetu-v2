// "Judge, give us your resume": upload a PDF, see the facts the agent read, and click a fact to light up
// the exact line it came from on the page. Nothing is stored.
import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, FileUp, FileWarning, ScanLine, ShieldAlert, ShieldCheck, Upload } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ApiError } from "../../lib/api";
import { apiX, type ParsedFact, type ParseResult } from "../../lib/apiExtra";
import { TYPE_LABEL } from "../../lib/format";
import { BudgetChip, SourceBadge } from "../../components/Proof";
import { Badge, Button, Card, cx, PageHeader, SectionTitle, Spinner } from "../../components/ui";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

interface Problem {
  title: string;
  body: string;
}

function problemFor(e: unknown): Problem {
  if (e instanceof ApiError) {
    const d = e.detail as { error?: string; message?: string } | string;
    const msg = typeof d === "object" && d?.message ? d.message : typeof d === "string" ? d : e.message;
    if (e.status === 413) return { title: "That PDF is too big", body: msg };
    if (e.status === 415) return { title: "That is not a PDF", body: msg };
    if (typeof d === "object" && d?.error === "no_text") return { title: "No selectable text in this PDF", body: msg };
    if (e.status === 422) return { title: "We could not read that PDF", body: msg };
    return { title: "Something went wrong", body: msg };
  }
  return { title: "Could not reach the server", body: "Check that the API is running, then try again." };
}

const KIND_LABEL: Record<string, string> = { skill: "Skills", education: "Education", project: "Projects", experience: "Experience", credential: "Credentials", hours: "Hours" };

export default function ResumeLab() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [res, setRes] = useState<ParseResult | null>(null);
  const [pdfData, setPdfData] = useState<ArrayBuffer | null>(null);
  const [name, setName] = useState("");
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const run = useCallback(async (file: File | Blob, fileName: string) => {
    setBusy(true);
    setProblem(null);
    setRes(null);
    setName(fileName);
    try {
      const buf = await file.arrayBuffer();
      const out = await apiX.parseResume(file, fileName);
      setPdfData(buf);
      setRes(out);
    } catch (e) {
      setProblem(problemFor(e));
    } finally {
      setBusy(false);
    }
  }, []);

  async function useSample() {
    const r = await fetch("/sample-resume.pdf");
    await run(await r.blob(), "sample-resume.pdf");
  }

  return (
    <>
      <PageHeader
        title="Try it on your resume"
        lead="Upload any resume PDF. The agent reads it, lists the facts it found, and lets you click each one to see the exact line it came from. Nothing is saved."
      />

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          const f = e.dataTransfer.files[0];
          if (f) void run(f, f.name);
        }}
        className={cx("mb-8 flex flex-wrap items-center gap-5 rounded-xl border-2 border-dashed bg-surface px-6 py-6 transition-colors", drag ? "border-accent bg-accent-soft" : "border-line-strong")}
      >
        <div className="grid size-12 place-items-center rounded-xl bg-accent-soft text-accent">
          <FileUp className="size-6" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-lg font-bold">{name && !problem ? name : "Drop a PDF here"}</p>
          <p className="text-sm text-muted">PDF only, up to 5 MB. Photos and scans have no text to read, so they will not work.</p>
        </div>
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void run(f, f.name);
            e.target.value = "";
          }}
        />
        <Button onClick={() => input.current?.click()} busy={busy}>
          <Upload className="size-4" /> Choose a PDF
        </Button>
        <Button variant="secondary" onClick={useSample} disabled={busy}>
          Use a sample resume
        </Button>
      </div>

      {busy && <Spinner label="Reading the PDF and checking it for hidden instructions" />}
      {problem && (
        <div className="flex items-start gap-3 rounded-xl border border-warn/30 bg-warn-soft p-5 text-warn" role="alert">
          {problem.title.startsWith("No selectable") ? <ScanLine className="mt-0.5 size-6 shrink-0" /> : <FileWarning className="mt-0.5 size-6 shrink-0" />}
          <div>
            <p className="text-lg font-bold">{problem.title}</p>
            <p className="mt-0.5">{problem.body}</p>
          </div>
        </div>
      )}
      {res && pdfData && !busy && <Result res={res} data={pdfData} />}
    </>
  );
}

function Result({ res, data }: { res: ParseResult; data: ArrayBuffer }) {
  const [sel, setSel] = useState<string | null>(res.facts[0]?.id ?? null);
  const selected = res.facts.find((f) => f.id === sel) ?? null;
  const groups = Object.entries(
    res.facts.reduce<Record<string, ParsedFact[]>>((a, f) => {
      (a[f.kind] ??= []).push(f);
      return a;
    }, {}),
  );

  return (
    <div className="rise space-y-6">
      {res.guard.hostile && (
        <div className="flex items-start gap-3 rounded-xl border border-danger/30 bg-danger-soft p-5 text-danger" role="alert">
          <ShieldAlert className="mt-0.5 size-6 shrink-0" />
          <div>
            <p className="text-lg font-bold">Hidden text found, and ignored</p>
            <p className="mt-0.5 text-sm">{res.guard.note}</p>
            {res.guard.hidden_text.map((h, i) => (
              <p key={i} className="mt-2 rounded bg-surface/70 px-3 py-2 font-mono text-xs">
                {h.page ? `page ${h.page}: ` : ""}
                {h.text}
              </p>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Badge tone={res.guard.hostile ? "danger" : "accent"}>
          <ShieldCheck className="size-3.5" /> {res.guard.hostile ? "Guard: hostile text blocked" : "Guard: no hidden instructions"}
        </Badge>
        <Badge>{res.facts.length} facts read</Badge>
        <Badge tone="warn" title="A resume is not proof. Facts stay self-claims until an organiser verifies them.">
          All self-claims
        </Badge>
        <span className="ml-auto">
          <BudgetChip b={res.budget} />
        </span>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_26rem]">
        <section>
          <SectionTitle aside={<span className="text-xs text-faint">Click a fact to light it up</span>}>Your PDF</SectionTitle>
          <PdfView data={data} facts={res.facts} selected={selected} onPick={setSel} />
        </section>

        <aside className="space-y-8 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:self-start lg:overflow-y-auto lg:pr-1">
          <section>
            <SectionTitle>Facts the agent found</SectionTitle>
            {res.facts.length === 0 ? (
              <p className="rounded-xl border border-dashed border-line-strong p-5 text-sm text-muted">No facts could be read from this PDF.</p>
            ) : (
              <div className="space-y-5">
                {groups.map(([kind, fs]) => (
                  <div key={kind}>
                    <p className="mb-1.5 text-xs font-bold uppercase tracking-wider text-faint">{KIND_LABEL[kind] ?? kind}</p>
                    <Card className="divide-y divide-line">
                      {fs.map((f) => (
                        <button
                          key={f.id}
                          onClick={() => setSel(f.id)}
                          className={cx("flex w-full cursor-pointer items-start gap-3 px-4 py-3 text-left transition-colors", sel === f.id ? "bg-accent-soft" : "hover:bg-paper")}
                          aria-pressed={sel === f.id}
                        >
                          <span className="min-w-0 flex-1">
                            <span className="block text-sm font-semibold">{f.value}</span>
                            <span className="mt-1 flex items-center gap-2">
                              <SourceBadge source={f.source} />
                              <span className="text-xs text-faint">page {f.boxes[0]?.page}</span>
                            </span>
                          </span>
                        </button>
                      ))}
                    </Card>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section>
            <SectionTitle>Where this could go</SectionTitle>
            <Card className="divide-y divide-line">
              {res.matches.length === 0 && <p className="p-4 text-sm text-muted">No open posting matched yet.</p>}
              {res.matches.map((m) => (
                <div key={m.opportunity_id} className="px-4 py-3">
                  <p className="text-sm font-bold leading-snug">{m.title}</p>
                  <p className="text-xs text-muted">
                    {TYPE_LABEL[m.type] ?? m.type} &middot; {m.org}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <Badge tone="accent">{Math.round(m.fit * 100)}% match</Badge>
                    {m.matched_skills.slice(0, 3).map((s) => (
                      <Badge key={s}>{s}</Badge>
                    ))}
                  </div>
                </div>
              ))}
            </Card>
          </section>
        </aside>
      </div>
    </div>
  );
}

/** Renders every page with pdf.js and overlays the fact boxes. Coordinates are PDF points from the top-left. */
function PdfView({ data, facts, selected, onPick }: { data: ArrayBuffer; facts: ParsedFact[]; selected: ParsedFact | null; onPick: (id: string) => void }) {
  const [pages, setPages] = useState<{ w: number; h: number }[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const canvases = useRef<(HTMLCanvasElement | null)[]>([]);
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(Math.min(el.clientWidth, 760)));
    ro.observe(el);
    setWidth(Math.min(el.clientWidth, 760));
    return () => ro.disconnect();
  }, []);

  const docRef = useRef<pdfjs.PDFDocumentProxy | null>(null);
  useEffect(() => {
    let live = true;
    const task = pdfjs.getDocument({ data: data.slice(0) });
    (async () => {
      try {
        const doc = await task.promise;
        const sizes: { w: number; h: number }[] = [];
        for (let i = 1; i <= Math.min(doc.numPages, 6); i++) {
          const vp = (await doc.getPage(i)).getViewport({ scale: 1 });
          sizes.push({ w: vp.width, h: vp.height });
        }
        docRef.current = doc;
        if (live) setPages(sizes);
      } catch (e) {
        if (live) setErr(e instanceof Error ? e.message : "Could not draw the PDF");
      }
    })();
    return () => {
      live = false;
      docRef.current = null;
      void task.destroy();
    };
  }, [data]);

  // draw once the canvases exist, and again if the column is resized
  useEffect(() => {
    const doc = docRef.current;
    if (!doc || !pages.length) return;
    let live = true;
    (async () => {
      for (let i = 1; i <= pages.length; i++) {
        const c = canvases.current[i - 1];
        if (!c || !live) continue;
        const p = await doc.getPage(i);
        const base = p.getViewport({ scale: 1 });
        const vp = p.getViewport({ scale: (width / base.width) * (window.devicePixelRatio || 1) });
        c.width = vp.width;
        c.height = vp.height;
        await p.render({ canvas: c, viewport: vp }).promise;
      }
    })().catch(() => undefined);
    return () => {
      live = false;
    };
  }, [pages, width]);

  useEffect(() => {
    if (!selected) return;
    document.getElementById(`pdfbox-${selected.id}-0`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [selected]);

  return (
    <div ref={wrap} className="space-y-4">
      {err && (
        <p className="flex items-center gap-2 rounded-lg bg-warn-soft p-3 text-sm text-warn">
          <AlertTriangle className="size-4" /> {err}
        </p>
      )}
      {pages.map((pg, i) => (
        <div key={i} className="relative mx-auto overflow-hidden rounded-lg bg-white shadow-md ring-1 ring-line" style={{ width, height: (width * pg.h) / pg.w }}>
          <canvas ref={(el) => void (canvases.current[i] = el)} style={{ width: "100%", height: "100%" }} />
          {facts.flatMap((f) =>
            f.boxes
              .filter((b) => b.page === i + 1)
              .map((b, j) => {
                const on = selected?.id === f.id;
                return (
                  <button
                    key={`${f.id}-${j}`}
                    id={`pdfbox-${f.id}-${j}`}
                    onClick={() => onPick(f.id)}
                    aria-label={f.value}
                    className={cx(
                      "absolute cursor-pointer rounded-sm transition-all",
                      on ? "z-10 bg-accent/30 shadow-[0_0_0_4px_rgba(11,107,95,0.18)] ring-2 ring-accent" : "border-b-2 border-accent/30 hover:bg-accent/10",
                    )}
                    style={{
                      left: `${(b.bbox[0] / b.page_width) * 100 - 0.5}%`,
                      top: `${(b.bbox[1] / b.page_height) * 100 - 0.3}%`,
                      width: `${((b.bbox[2] - b.bbox[0]) / b.page_width) * 100 + 1}%`,
                      height: `${((b.bbox[3] - b.bbox[1]) / b.page_height) * 100 + 0.6}%`,
                    }}
                  />
                );
              }),
          )}
        </div>
      ))}
    </div>
  );
}
