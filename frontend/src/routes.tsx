// The route + nav registry. To add a page: create it under src/pages/<area>/, add ONE entry below.
// `stub: true` shows a "soon" tag in the sidebar. Other agents replace the stub element in place.
import type { LucideIcon } from "lucide-react";
import { Compass, Bot, SlidersHorizontal, ClipboardList, BadgeCheck, Users, FlaskConical, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import type { Role } from "./lib/api";
import Feed from "./pages/seeker/Feed";
import AgentPage from "./pages/seeker/Agent";
import MandatePage from "./pages/seeker/Mandate";
import Applications from "./pages/seeker/Applications";
import Coach from "./pages/seeker/Coach";
import Passport from "./pages/seeker/Passport";
import PosterConsole from "./pages/poster/PosterConsole";
import GateRoom from "./pages/ops/GateRoom";
import Proof from "./pages/ops/Proof";

export type NavGroup = "Seeker" | "Poster" | "Platform";
export const NAV_GROUPS: NavGroup[] = ["Seeker", "Poster", "Platform"];

export interface AppRoute {
  path: string;
  label: string;
  icon: LucideIcon;
  group: NavGroup;
  element: ReactNode;
  /** which demo personas see this entry; omitted = everyone */
  roles?: Role[];
  /** false = routable but not shown in the sidebar */
  nav?: boolean;
  stub?: boolean;
}

export const ROUTES: AppRoute[] = [
  // ---- seeker (built) ----
  { path: "/feed", label: "Opportunities", icon: Compass, group: "Seeker", roles: ["person"], element: <Feed /> },
  { path: "/agent", label: "My agent", icon: Bot, group: "Seeker", roles: ["person"], element: <AgentPage /> },
  { path: "/mandate", label: "Mandate", icon: SlidersHorizontal, group: "Seeker", roles: ["person"], element: <MandatePage /> },
  { path: "/applications", label: "Applications", icon: ClipboardList, group: "Seeker", roles: ["person"], element: <Applications /> },
  { path: "/applications/:id/coach", label: "Why not selected?", icon: ClipboardList, group: "Seeker", roles: ["person"], nav: false, element: <Coach /> },
  { path: "/passport", label: "Passport", icon: BadgeCheck, group: "Seeker", roles: ["person"], element: <Passport /> },
  // ---- extension points (stubs, built later) ----
  { path: "/poster", label: "Poster console", icon: Users, group: "Poster", roles: ["poster", "organiser"], element: <PosterConsole /> },
  { path: "/gate", label: "Gate Room", icon: FlaskConical, group: "Platform", roles: ["admin"], element: <GateRoom /> },
  { path: "/proof", label: "Proof ledger", icon: ShieldCheck, group: "Platform", roles: ["organiser", "admin"], element: <Proof /> },
];

export const routesFor = (role: Role) => ROUTES.filter((r) => !r.roles || r.roles.includes(role));
export const homeFor = (role: Role) => (role === "person" ? "/feed" : role === "admin" ? "/gate" : "/poster");
