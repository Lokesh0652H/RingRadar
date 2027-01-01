import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bell,
  Building2,
  Database,
  FileSearch,
  FlaskConical,
  Moon,
  Palette,
  Search,
  Settings,
  ShieldCheck,
  Sun,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { apiFetch, HealthResponse, RingCandidate } from "../api";
import { useTheme } from "../hooks/useTheme";
import { CommandPalette } from "./CommandPalette";

const TOP_NAV = [
  { to: "/", label: "Overview", match: (p: string) => p === "/" },
  { to: "/radar", label: "Live Radar", match: (p: string) => p.startsWith("/radar") },
  { to: "/rings", label: "Cases", match: (p: string) => p.startsWith("/rings") },
  { to: "/benchmark", label: "Benchmark", match: (p: string) => p.startsWith("/benchmark") },
  { to: "/privacy", label: "Privacy", match: (p: string) => p.startsWith("/privacy") },
  { to: "/data", label: "Manage", match: (p: string) => p.startsWith("/data") || p.startsWith("/training") },
];

const RAIL_ITEMS = [
  { to: "/data", label: "Data & Banks", icon: Database },
  { to: "/training", label: "Training Lab", icon: FlaskConical },
  { to: "/banks/bank_0", label: "Bank Console", icon: Building2 },
  { to: "/audit", label: "Audit Log", icon: FileSearch },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  const location = useLocation();
  const { theme, toggleTheme } = useTheme();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [healthOpen, setHealthOpen] = useState(false);
  const [bellOpen, setBellOpen] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const healthQ = useQuery({
    queryKey: ["health"],
    queryFn: () => apiFetch<HealthResponse>("/health"),
    refetchInterval: 10000,
  });

  const ringsQ = useQuery({
    queryKey: ["rings-badge"],
    queryFn: () => apiFetch<RingCandidate[]>("/rings?limit=5"),
    refetchInterval: 10000,
  });

  const topRing = ringsQ.data?.[0];
  const isAllOk = healthQ.data?.status === "ok";

  return (
    <div className="min-h-screen bg-[var(--canvas)] p-3 md:p-6 transition-colors duration-200">
      <div className="mx-auto flex min-h-[calc(100vh-48px)] max-w-[1680px] flex-col rounded-[32px] border border-[var(--line)] bg-[var(--shell)] p-4 md:p-6 shadow-[var(--shadow-card)]">
        {/* Pill Top Bar */}
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <Link
            to="/"
            className="flex items-center gap-2.5 rounded-full border border-[var(--line)] bg-[var(--card)] py-1.5 pl-2 pr-4 shadow-[var(--shadow-card)] transition hover:border-[var(--line-strong)]"
          >
            <span
              className="flex h-8 w-8 items-center justify-center rounded-full text-white"
              style={{ background: "var(--accent-grad)" }}
            >
              <ShieldCheck className="h-4 w-4" />
            </span>
            <span className="text-[15px] font-bold tracking-tight text-[var(--ink)]">RingRadar</span>
          </Link>

          <nav
            aria-label="Primary"
            className="flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--card)] p-1 shadow-[var(--shadow-card)]"
          >
            {TOP_NAV.map((item) => {
              const target = item.to === "/rings" ? (topRing ? `/rings/${topRing.ring_id}` : "/radar") : item.to;
              const active = item.match(location.pathname);
              return (
                <Link
                  key={item.label}
                  to={target}
                  className={`rounded-full px-3.5 py-1.5 text-[14px] font-medium transition ${
                    active
                      ? "bg-[var(--action-bg)] text-[var(--action-ink)]"
                      : "text-[var(--ink-2)] hover:text-[var(--ink)]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="relative flex items-center gap-2">
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--card)] px-3 py-2 text-[13px] text-[var(--ink-2)] shadow-[var(--shadow-card)] transition hover:border-[var(--line-strong)] hover:text-[var(--ink)]"
            >
              <Search className="h-4 w-4" />
              <span className="sr-only">Command palette </span>
              <span className="hidden sm:inline font-mono text-[12px]">⌘K</span>
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setBellOpen((v) => !v);
                  setHealthOpen(false);
                }}
                aria-label="Ring alerts"
                className="relative flex h-9 w-9 items-center justify-center rounded-full border border-[var(--line)] bg-[var(--card)] text-[var(--ink)] shadow-[var(--shadow-card)] transition hover:border-[var(--line-strong)]"
              >
                <Bell className="h-4 w-4" />
                {(ringsQ.data?.length ?? 0) > 0 && (
                  <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-[var(--accent)]" />
                )}
              </button>
              {bellOpen && (
                <div className="absolute right-0 z-40 mt-2 w-72 rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-3 shadow-[var(--shadow-float)]">
                  <div className="mb-2 text-[13px] font-semibold text-[var(--ink)]">Recent Rings</div>
                  {(ringsQ.data?.length ?? 0) === 0 ? (
                    <div className="text-[12px] text-[var(--ink-3)]">No rings assembled yet.</div>
                  ) : (
                    <div className="space-y-1.5">
                      {ringsQ.data?.slice(0, 4).map((r) => (
                        <Link
                          key={r.ring_id}
                          to={`/rings/${r.ring_id}`}
                          onClick={() => setBellOpen(false)}
                          className="block rounded-xl bg-[var(--card-muted)] px-3 py-2 text-[12px] transition hover:opacity-80"
                        >
                          <div className="font-mono font-medium text-[var(--ink)]">{r.ring_id}</div>
                          <div className="text-[var(--ink-2)]">
                            {r.banks.join(", ")} · score {r.ring_score.toFixed(3)}
                          </div>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setHealthOpen((v) => !v);
                  setBellOpen(false);
                }}
                className="flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--card)] px-3 py-1.5 text-[13px] font-medium text-[var(--ink)] shadow-[var(--shadow-card)] transition hover:border-[var(--line-strong)]"
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    isAllOk ? "bg-[var(--teal)]" : "bg-[var(--crimson)]"
                  }`}
                />
                <span className="hidden md:inline">{isAllOk ? "Consortium OK" : "Degraded"}</span>
              </button>
              {healthOpen && (
                <div className="absolute right-0 z-40 mt-2 w-64 rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-4 shadow-[var(--shadow-float)]">
                  <div className="mb-2 text-[13px] font-semibold text-[var(--ink)]">Service Health</div>
                  <div className="space-y-2 text-[13px]">
                    <div className="flex items-center justify-between">
                      <span className="text-[var(--ink-2)]">Coordinator</span>
                      <span className="font-mono text-[12px] text-[var(--teal)]">
                        {healthQ.data?.coordinator ?? "..."}
                      </span>
                    </div>
                    {healthQ.data?.banks &&
                      Object.entries(healthQ.data.banks).map(([bid, info]) => (
                        <div key={bid} className="flex items-center justify-between">
                          <span className="text-[var(--ink-2)]">{bid}</span>
                          <span
                            className={`font-mono text-[12px] ${
                              info.status === "ok" ? "text-[var(--teal)]" : "text-[var(--crimson)]"
                            }`}
                          >
                            {info.status}
                          </span>
                        </div>
                      ))}
                  </div>
                </div>
              )}
            </div>

            <div className="hidden xl:flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--card)] py-1 pl-1.5 pr-3 shadow-[var(--shadow-card)]">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--accent-soft)] text-[12px] font-bold text-[var(--accent-ink)]">
                OP
              </span>
              <div className="leading-tight">
                <div className="text-[12px] font-semibold text-[var(--ink)]">Consortium</div>
                <div className="text-[12px] text-[var(--ink-3)]">RBIH / NPCI</div>
              </div>
            </div>
          </div>
        </header>

        {/* Body: Floating Left Icon Rail + Main Bento Content */}
        <div className="flex flex-1 gap-5">
          <aside
            aria-label="Quick tools"
            className="hidden lg:flex w-14 shrink-0 flex-col items-center justify-between self-start sticky top-6 rounded-full border border-[var(--line)] bg-[var(--card)] py-3 shadow-[var(--shadow-card)]"
          >
            <button
              type="button"
              onClick={toggleTheme}
              title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
              aria-label="Toggle theme"
              className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--card-muted)] text-[var(--ink)] transition hover:scale-95"
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>

            <div className="my-3 h-px w-6 bg-[var(--line)]" />

            <div className="flex flex-col items-center gap-2">
              {RAIL_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = location.pathname.startsWith(item.to.split("/").slice(0, 2).join("/"));
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    title={item.label}
                    aria-label={item.label}
                    className={`flex h-10 w-10 items-center justify-center rounded-full transition ${
                      active
                        ? "bg-[var(--action-bg)] text-[var(--action-ink)]"
                        : "text-[var(--ink-2)] hover:bg-[var(--card-muted)] hover:text-[var(--ink)]"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </Link>
                );
              })}
            </div>

            <div className="my-3 h-px w-6 bg-[var(--line)]" />

            <Link
              to="/design"
              title="Design System"
              aria-label="Design System"
              className={`flex h-10 w-10 items-center justify-center rounded-full transition ${
                location.pathname === "/design"
                  ? "bg-[var(--action-bg)] text-[var(--action-ink)]"
                  : "text-[var(--ink-2)] hover:bg-[var(--card-muted)] hover:text-[var(--ink)]"
              }`}
            >
              <Palette className="h-4 w-4" />
            </Link>
          </aside>

          <main className="min-w-0 flex-1">
            <AnimatePresence mode="wait">
              <motion.div
                key={location.pathname}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.18, ease: "easeOut" }}
              >
                <Outlet />
              </motion.div>
            </AnimatePresence>
          </main>
        </div>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />
    </div>
  );
}
