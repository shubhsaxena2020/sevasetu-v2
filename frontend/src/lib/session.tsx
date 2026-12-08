// Demo persona switcher: each persona is a demo-token login. Poster/organiser org ids are looked
// up from the seeded postings so nothing is hard-coded to a generated hash.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setReauth, setToken, type Role } from "./api";

export interface Persona {
  key: string;
  label: string;
  caption: string;
  sub: string;
  role: Role;
  /** demo only: date of birth, to pre-fill the teen's test Aadhaar QR */
  dob?: string;
  /** a seeded posting whose owning org this persona acts for */
  orgFromPosting?: string;
}

export const PERSONAS: Persona[] = [
  { key: "aarti", label: "Aarti", caption: "Seeker, age 16", sub: "p-aarti", role: "person", dob: "2010-03-14" },
  { key: "kabir", label: "Kabir", caption: "Seeker, age 17, needs parent approval", sub: "p-50505b5150e040d5be74c9904c2b5417", role: "person", dob: "2009-05-10" },
  { key: "poster", label: "Gomti Reading Circle", caption: "Poster of the freelance gig", sub: "poster-gomti", role: "poster", orgFromPosting: "demo-gig" },
  { key: "organiser", label: "Awadh Code Club", caption: "Organiser", sub: "organiser-awadh", role: "organiser", orgFromPosting: "demo-drive" },
  { key: "admin", label: "Platform admin", caption: "Gate Room and audit", sub: "admin-platform", role: "admin" },
];

interface Session {
  persona: Persona;
  orgId: string | null;
  /** bumps on every persona switch so pages refetch */
  epoch: number;
  ready: boolean;
  error: string | null;
  switchTo: (key: string) => void;
}

const Ctx = createContext<Session | null>(null);
export const useSession = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error("useSession outside SessionProvider");
  return c;
};

export function SessionProvider({ children }: { children: ReactNode }) {
  const [key, setKey] = useState(() => localStorage.getItem("persona") ?? "aarti");
  const [orgId, setOrgId] = useState<string | null>(null);
  const [epoch, setEpoch] = useState(0);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const persona = PERSONAS.find((p) => p.key === key) ?? PERSONAS[0];

  useEffect(() => {
    let live = true;
    setReady(false);
    setError(null);
    (async () => {
      // The API can still be starting when the page first loads: retry sign-in for ~15 s before showing an error.
      let org: string | null = null;
      let token = "";
      for (let attempt = 0; ; attempt++) {
        try {
          if (persona.orgFromPosting) org = (await api.opportunity(persona.orgFromPosting)).org.id;
          token = (await api.demoToken(persona.sub, persona.role, org)).token;
          break;
        } catch (e) {
          if (!live || attempt >= 14) throw e;
          await new Promise((r) => setTimeout(r, 1000));
        }
      }
      if (!live) return;
      setToken(token);
      setReauth(async () => (await api.demoToken(persona.sub, persona.role, org)).token);
      setOrgId(org);
      setEpoch((e) => e + 1);
      setReady(true);
    })().catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [persona]);

  const switchTo = useCallback((k: string) => {
    localStorage.setItem("persona", k);
    setKey(k);
  }, []);
  const value = useMemo(() => ({ persona, orgId, epoch, ready, error, switchTo }), [persona, orgId, epoch, ready, error, switchTo]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
