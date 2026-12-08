import { NavLink, Outlet, matchPath, useLocation, useNavigate } from "react-router-dom";
import { Check } from "lucide-react";
import { BRAND, BRAND_SHORT } from "../lib/brand";
import { PERSONAS, useSession } from "../lib/session";
import { initials } from "../lib/format";
import { NAV_GROUPS, homeFor, routesFor } from "../routes";
import { Spinner, ErrorBox, cx } from "./ui";

function Wordmark() {
  return (
    <div className="flex items-center gap-2.5" title={BRAND}>
      <div className="grid size-9 place-items-center rounded-lg bg-accent text-white">
        <svg viewBox="0 0 32 32" className="size-6" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round">
          <path d="M10 6v20M22 6v20M10 12h12M10 20h12" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="text-xl font-extrabold tracking-tight">{BRAND_SHORT}</div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-faint">working title</div>
      </div>
    </div>
  );
}

function PersonaSwitcher() {
  const { persona, switchTo } = useSession();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const pick = (key: string) => {
    const next = PERSONAS.find((p) => p.key === key);
    switchTo(key);
    // A page the new role cannot use would only show an error: go to that role's home instead.
    if (next && !routesFor(next.role).some((r) => matchPath(r.path, pathname))) navigate(homeFor(next.role));
  };
  return (
    <div className="rounded-xl border border-line bg-paper/60 p-1.5" role="radiogroup" aria-label="Demo persona">
      <div className="px-2 pb-1 pt-0.5 text-[11px] font-bold uppercase tracking-wider text-faint">Viewing as</div>
      {PERSONAS.map((p) => {
        const on = p.key === persona.key;
        return (
          <button
            key={p.key}
            role="radio"
            aria-checked={on}
            onClick={() => pick(p.key)}
            className={cx(
              "flex w-full cursor-pointer items-center gap-3 rounded-lg px-2 py-1 text-left transition-colors",
              on ? "bg-surface shadow-sm ring-1 ring-line" : "hover:bg-surface/70",
            )}
          >
            <span className={cx("grid size-7 shrink-0 place-items-center rounded-full text-xs font-bold", on ? "bg-accent text-white" : "bg-line text-muted")}>{initials(p.label)}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-bold">{p.label}</span>
              {on && <span className="block truncate text-xs text-muted">{p.caption}</span>}
            </span>
            {on && <Check className="size-4 text-accent" />}
          </button>
        );
      })}
    </div>
  );
}

export default function Layout() {
  const { persona, ready, error } = useSession();
  const groups = NAV_GROUPS.map((g) => ({ g, items: routesFor(persona.role).filter((r) => r.group === g && r.nav !== false) })).filter((x) => x.items.length);
  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-72 shrink-0 flex-col gap-4 border-r border-line bg-surface px-4 py-5 lg:flex">
        <Wordmark />
        <PersonaSwitcher />
        <nav className="flex-1 space-y-3 overflow-y-auto" aria-label="Main">
          {groups.map(({ g, items }) => (
            <div key={g}>
              <div className="px-3 pb-1 text-[11px] font-bold uppercase tracking-wider text-faint">{g}</div>
              <ul className="space-y-0.5">
                {items.map((r) => (
                  <li key={r.path}>
                    <NavLink
                      to={r.path}
                      className={({ isActive }) =>
                        cx(
                          "flex items-center gap-3 rounded-lg px-3 py-1.5 text-[15px] font-semibold transition-colors",
                          isActive ? "bg-accent-soft text-accent-dark" : "text-muted hover:bg-paper hover:text-ink",
                        )
                      }
                    >
                      <r.icon className="size-5" />
                      {r.label}
                      {r.stub && <span className="ml-auto rounded bg-paper px-1.5 py-0.5 text-[10px] font-bold uppercase text-faint ring-1 ring-line">soon</span>}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <p className="px-2 text-xs leading-snug text-faint">Demo data is synthetic. Every number the agent shows is an estimate, not a promise.</p>
      </aside>
      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-6xl px-6 py-10 lg:px-12">
          {error ? <ErrorBox error={new Error(`Could not sign in the demo persona: ${error}`)} /> : !ready ? <Spinner label="Signing in" /> : <Outlet />}
        </div>
      </main>
    </div>
  );
}
