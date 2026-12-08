// The route + nav registry. To add a page: create it under src/pages/<area>/, add ONE entry below.
// `stub: true` shows a "soon" tag in the sidebar. Other agents replace the stub element in place.
import type { LucideIcon } from "lucide-react";
import { Compass, Bot, SlidersHorizontal, ClipboardList, BadgeCheck, Users, FlaskConical, ShieldCheck, FileCheck2, ShieldAlert, ScanSearch, UserCheck, UsersRound, Gauge, TrendingUp, MapPinned } from "lucide-react";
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
import EvalDashboard from "./pages/ops/EvalDashboard";
import Proof from "./pages/ops/Proof";
import Tailor from "./pages/seeker/Tailor";
import Trap from "./pages/seeker/Trap";
import ResumeLab from "./pages/seeker/ResumeLab";
import Teen from "./pages/seeker/Teen";
import TeamAgent from "./pages/organiser/TeamAgent";
import SkillGaps from "./pages/seeker/SkillGaps";
import Coverage from "./pages/ops/Coverage";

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
  { path: "/skill-gaps", label: "Skill gaps", icon: TrendingUp, group: "Seeker", roles: ["person"], element: <SkillGaps /> },
  { path: "/tailor", label: "Tailor", icon: FileCheck2, group: "Seeker", roles: ["person"], element: <Tailor /> },
  { path: "/tailor/:oppId", label: "Tailor", icon: FileCheck2, group: "Seeker", roles: ["person"], nav: false, element: <Tailor /> },
  { path: "/applications/:id/tailor", label: "Tailor", icon: FileCheck2, group: "Seeker", roles: ["person"], nav: false, element: <Tailor /> },
  { path: "/trap", label: "The trap", icon: ShieldAlert, group: "Seeker", roles: ["person"], element: <Trap /> },
  { path: "/resume-lab", label: "Try your resume", icon: ScanSearch, group: "Seeker", roles: ["person"], element: <ResumeLab /> },
  { path: "/parent-approval", label: "Parent approval", icon: UserCheck, group: "Seeker", roles: ["person"], element: <Teen /> },
  { path: "/teams", label: "Team Agent", icon: UsersRound, group: "Poster", roles: ["organiser"], element: <TeamAgent /> },
  // ---- extension points (stubs, built later) ----
  { path: "/poster", label: "Poster console", icon: Users, group: "Poster", roles: ["poster", "organiser"], element: <PosterConsole /> },
  { path: "/gate", label: "Gate Room", icon: FlaskConical, group: "Platform", roles: ["admin"], element: <GateRoom /> },
  { path: "/eval", label: "Eval dashboard", icon: Gauge, group: "Platform", roles: ["admin"], element: <EvalDashboard /> },
  { path: "/coverage", label: "Coverage gaps", icon: MapPinned, group: "Platform", roles: ["organiser", "admin"], element: <Coverage /> },
  { path: "/proof", label: "Proof ledger", icon: ShieldCheck, group: "Platform", roles: ["organiser", "admin"], element: <Proof /> },
];

export const routesFor = (role: Role) => ROUTES.filter((r) => !r.roles || r.roles.includes(role));
export const homeFor = (role: Role) => (role === "person" ? "/feed" : role === "admin" ? "/gate" : "/poster");
