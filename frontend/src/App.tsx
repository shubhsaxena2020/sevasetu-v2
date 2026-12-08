import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { useSession } from "./lib/session";
import { ROUTES, homeFor } from "./routes";
import Verify from "./pages/Verify";

function Home() {
  const { persona } = useSession();
  return <Navigate to={homeFor(persona.role)} replace />;
}

export default function App() {
  return (
    <Routes>
      {/* public: opened from a credential QR on a judge's phone, no sign-in needed */}
      <Route path="/verify/credential/:id" element={<Verify />} />
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        {ROUTES.map((r) => (
          <Route key={r.path} path={r.path} element={r.element} />
        ))}
        <Route path="*" element={<Home />} />
      </Route>
    </Routes>
  );
}
