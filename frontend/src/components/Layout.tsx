import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Building2,
  Database,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Lock,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { apiFetch, HealthResponse, TrainingRun } from "../api";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/data", label: "Data & Banks", icon: Database },
  { to: "/training", label: "Training Lab", icon: FlaskConical },
  { to: "/radar", label: "Live Radar", icon: Activity },
  { to: "/banks/bank_0", label: "Bank Console", icon: Building2 },
  { to: "/benchmark", label: "Benchmark", icon: BarChart3 },
  { to: "/privacy", label: "Privacy Lab", icon: Lock },
  { to: "/audit", label: "Audit Log", icon: FileSearch },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  const location = useLocation();
  const healthQ = useQuery({
    queryKey: ["health"],
    queryFn: () => apiFetch<HealthResponse>("/health"),
    refetchInterval: 10000,
  });
  const runsQ = useQuery({
    queryKey: ["training-runs"],
    queryFn: () => apiFetch<TrainingRun[]>("/training/runs"),
  });

  const activeRun = runsQ.data?.find((r) => r.run_id.startsWith("bee_eps8")) ?? runsQ.data?.[0];

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-6 flex items-center gap-2 px-2">
          <ShieldCheck className="h-6 w-6 text-emerald-400" />
          <div>
            <div className="text-sm font-semibold tracking-wide text-white">RingRadar</div>
            <div className="text-[11px] text-slate-400">Cross-Bank Boundary Layer</div>
          </div>
        </div>
        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.to === "/"
                ? location.pathname === "/"
                : location.pathname.startsWith(item.to.split("/").slice(0, 2).join("/"));
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition ${
                  active
                    ? "bg-emerald-500/15 text-emerald-300 font-medium"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 bg-slate-900/40 px-6 py-3">
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <span className="text-slate-400">Services:</span>
            <span className="flex items-center gap-1.5">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthQ.data?.coordinator === "ok" ? "bg-emerald-400" : "bg-rose-500"
                }`}
              />
              <span>Coordinator</span>
            </span>
            {healthQ.data?.banks &&
              Object.entries(healthQ.data.banks).map(([bid, info]) => (
                <span key={bid} className="flex items-center gap-1.5">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      info.status === "ok" ? "bg-emerald-400" : "bg-rose-500"
                    }`}
                  />
                  <span>{bid}</span>
                </span>
              ))}
          </div>

          <div className="flex items-center gap-3 text-xs text-slate-300">
            <span className="rounded border border-slate-700 bg-slate-800/80 px-2 py-1">
              UPI-style synthetic benchmark
            </span>
            {activeRun && (
              <span className="rounded border border-emerald-800/60 bg-emerald-950/40 px-2 py-1 text-emerald-300">
                Active run: {activeRun.run_id}
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
