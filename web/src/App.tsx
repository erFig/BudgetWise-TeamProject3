import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import Layout from "@/components/Layout";
import { SheetsProvider } from "@/components/Sheets";
import { Logo } from "@/components/ui";
import Welcome from "@/pages/Welcome";
import Home from "@/pages/Home";
import Spending from "@/pages/Spending";
import Coach from "@/pages/Coach";
import Profile from "@/pages/Profile";

export default function App() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["state"],
    queryFn: api.state,
  });
  const loc = useLocation();
  if (isLoading)
    return (
      <div className="grid min-h-screen place-items-center">
        <Logo className="animate-pulse" />
      </div>
    );
  if (error || !data)
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center">
        <div>
          <Logo className="justify-center" />
          <p className="mt-4 text-muted">
            Can't reach the BudgetWise server. Is <code>python run.py</code>{" "}
            still running?
          </p>
        </div>
      </div>
    );
  if (!data.has_goal && loc.pathname !== "/welcome")
    return <Navigate to="/welcome" replace />;
  return (
    <SheetsProvider>
      <Routes>
        <Route path="/welcome" element={<Welcome />} />
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="/spending" element={<Spending />} />
          <Route
            path="/activity"
            element={<Navigate to="/spending" replace />}
          />
          <Route
            path="/insights"
            element={<Navigate to="/spending" replace />}
          />
          <Route path="/coach" element={<Coach />} />
          <Route path="/you" element={<Profile />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </SheetsProvider>
  );
}
