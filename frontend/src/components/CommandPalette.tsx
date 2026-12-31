import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Building2,
  Database,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Lock,
  Palette,
  Search,
  Settings,
} from "lucide-react";

const COMMANDS = [
  { label: "Overview", sub: "Consortium health & pipeline status", to: "/", icon: LayoutDashboard },
  { label: "Live Radar", sub: "Real-time cross-bank Stage & alerts", to: "/radar", icon: Activity },
  { label: "Data & Banks", sub: "Dataset manifest & bank shards", to: "/data", icon: Database },
  { label: "Training Lab", sub: "FedAvg & BEE+DP training runs", to: "/training", icon: FlaskConical },
  { label: "Bank Console", sub: "Per-bank advisories & local view", to: "/banks/bank_0", icon: Building2 },
  { label: "Benchmark", sub: "Single-bank vs Federated metrics", to: "/benchmark", icon: BarChart3 },
  { label: "Privacy Lab", sub: "Empirical leakage attacks & DP", to: "/privacy", icon: Lock },
  { label: "Audit Log", sub: "Hash-chained investigator log", to: "/audit", icon: FileSearch },
  { label: "Settings", sub: "Consortium defaults & reset", to: "/settings", icon: Settings },
  { label: "Design System", sub: "Tokens, components & chart theme", to: "/design", icon: Palette },
];

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) onClose();
      } else if (e.key === "Escape" && open) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const filtered = COMMANDS.filter(
    (c) =>
      c.label.toLowerCase().includes(query.toLowerCase()) ||
      c.sub.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-24 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-[20px] border border-[var(--line)] bg-[var(--card)] shadow-[var(--shadow-float)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-[var(--line)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--ink-3)]" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to page or tool..."
            className="w-full bg-transparent text-[15px] text-[var(--ink)] placeholder:text-[var(--ink-3)] focus:outline-none"
          />
          <span className="rounded-md border border-[var(--line)] px-1.5 py-0.5 text-[12px] text-[var(--ink-3)]">
            ESC
          </span>
        </div>
        <div className="max-h-80 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-[13px] text-[var(--ink-3)]">No matching pages.</div>
          ) : (
            filtered.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.to}
                  onClick={() => {
                    navigate(item.to);
                    onClose();
                    setQuery("");
                  }}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition hover:bg-[var(--card-muted)]"
                >
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--card-muted)] text-[var(--ink)]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-[14px] font-semibold text-[var(--ink)]">{item.label}</div>
                    <div className="text-[12px] text-[var(--ink-2)]">{item.sub}</div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
