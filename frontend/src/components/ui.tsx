// Small shared UI kit. Plain Tailwind; no component library.
import { Loader2, AlertTriangle } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

export const cx = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");

type Tone = "neutral" | "accent" | "warn" | "danger" | "info";
const TONES: Record<Tone, string> = {
  neutral: "bg-paper text-muted ring-line-strong",
  accent: "bg-accent-soft text-accent-dark ring-accent/25",
  warn: "bg-warn-soft text-warn ring-warn/25",
  danger: "bg-danger-soft text-danger ring-danger/25",
  info: "bg-info-soft text-info ring-info/25",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", TONES[tone])}>
      {children}
    </span>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  busy,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost"; size?: "sm" | "md" | "lg"; busy?: boolean }) {
  const v = {
    primary: "bg-accent text-white hover:bg-accent-dark shadow-sm",
    secondary: "bg-surface text-ink ring-1 ring-inset ring-line-strong hover:bg-paper",
    ghost: "text-accent hover:bg-accent-soft",
  }[variant];
  const s = { sm: "px-3 py-1.5 text-sm", md: "px-4 py-2.5 text-sm", lg: "px-6 py-3.5 text-base" }[size];
  return (
    <button
      {...rest}
      disabled={rest.disabled || busy}
      className={cx("inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50", v, s, className)}
    >
      {busy && <Loader2 className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={cx("rounded-xl border border-line bg-surface shadow-[0_1px_2px_rgba(19,32,29,0.04)]", className)}>{children}</section>;
}

export function PageHeader({ title, lead, actions }: { title: string; lead?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-3xl">
        <h1 className="text-4xl font-extrabold tracking-tight text-ink">{title}</h1>
        {lead && <p className="mt-2 text-lg leading-snug text-muted">{lead}</p>}
      </div>
      {actions}
    </header>
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-3">
      <h2 className="text-sm font-bold uppercase tracking-wider text-muted">{children}</h2>
      {aside}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-10 text-muted" role="status">
      <Loader2 className="size-5 animate-spin" /> {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-danger/30 bg-danger-soft p-4 text-danger" role="alert">
      <AlertTriangle className="mt-0.5 size-5 shrink-0" />
      <div className="text-sm">
        <p className="font-semibold">Something went wrong</p>
        <p className="mt-0.5">{error.message}</p>
        {onRetry && (
          <button onClick={onRetry} className="mt-2 cursor-pointer font-semibold underline">
            Try again
          </button>
        )}
      </div>
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong bg-surface/60 px-6 py-12 text-center">
      <p className="text-lg font-bold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-muted">{children}</div>}
    </div>
  );
}

export function Stat({ value, label, tone = "neutral" }: { value: ReactNode; label: string; tone?: "neutral" | "accent" | "warn" }) {
  const c = { neutral: "text-ink", accent: "text-accent", warn: "text-warn" }[tone];
  return (
    <div>
      <div className={cx("text-5xl font-extrabold tabular-nums tracking-tight", c)}>{value}</div>
      <div className="mt-1 text-sm font-semibold text-muted">{label}</div>
    </div>
  );
}

/** A horizontal range bar: the point estimate as a marker, the CI as a band. Values are 0-100. */
export function RangeBar({ value, lo, hi, tone = "accent" }: { value: number; lo: number; hi: number; tone?: "accent" | "muted" }) {
  const col = tone === "accent" ? "bg-accent" : "bg-faint";
  return (
    <div className="relative h-3 rounded-full bg-paper ring-1 ring-inset ring-line">
      <div className={cx("absolute inset-y-0 rounded-full opacity-25 transition-all duration-700", col)} style={{ left: `${lo}%`, width: `${Math.max(hi - lo, 1)}%` }} />
      <div className={cx("absolute top-1/2 h-5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full transition-all duration-700", col)} style={{ left: `${value}%` }} />
    </div>
  );
}
