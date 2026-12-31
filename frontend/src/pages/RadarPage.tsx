import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import cytoscape from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch, RingCandidate, TrainingRun } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

interface StreamState {
  status: string;
  run_id: string;
  speed: string;
  threshold: number;
  local_only: boolean;
  events_processed: number;
  alerts_count: number;
  events_per_sec?: number;
  latency_ms: { p50: number; p95: number; p99: number };
}

interface AlertItem {
  id: number;
  ring_id: string;
  banks: string[];
  num_accounts: number;
  amount_at_risk: number;
  ring_score: number;
  latency_ms: number;
  timestamp_sec: number;
}

const BANK_COLORS: Record<string, string> = {
  bank_0: "#38bdf8",
  bank_1: "#a78bfa",
  bank_2: "#f59e0b",
  bank_3: "#10b981",
};

export function RadarPage() {
  const qc = useQueryClient();
  const cyRef = useRef<HTMLDivElement>(null);
  const [runId, setRunId] = useState("bee_eps8_42");
  const [speed, setSpeed] = useState("max");
  const [threshold, setThreshold] = useState(0.35);
  const [localOnly, setLocalOnly] = useState(false);

  const runsQ = useQuery({ queryKey: ["training-runs"], queryFn: () => apiFetch<TrainingRun[]>("/training/runs") });
  const stateQ = useQuery({
    queryKey: ["stream-state"],
    queryFn: () => apiFetch<StreamState>("/stream/state"),
    refetchInterval: 2000,
  });
  const ringsQ = useQuery({
    queryKey: ["rings"],
    queryFn: () => apiFetch<RingCandidate[]>("/rings?limit=50"),
    refetchInterval: 3000,
  });
  const alertsQ = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiFetch<AlertItem[]>("/alerts?limit=50"),
    refetchInterval: 3000,
  });

  const startMut = useMutation({
    mutationFn: () =>
      apiFetch("/stream/start", {
        method: "POST",
        body: JSON.stringify({ run_id: runId, speed, threshold, local_only: localOnly, max_events: 2000 }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["stream-state", "rings", "alerts"] }),
  });

  const stopMut = useMutation({
    mutationFn: () => apiFetch("/stream/stop", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["stream-state"] }),
  });

  const rings = ringsQ.data || [];

  useEffect(() => {
    if (!cyRef.current || rings.length === 0) return;
    const elements: cytoscape.ElementDefinition[] = [];
    const seenNodes = new Set<string>();
    const topRings = rings.slice(0, 8);

    for (const r of topRings) {
      for (const tok of r.accounts) {
        if (!seenNodes.has(tok)) {
          seenNodes.add(tok);
          const bank = r.node_banks?.[tok] || "bank_0";
          const score = r.node_scores?.[tok] ?? 0.5;
          elements.push({
            data: {
              id: tok,
              label: `${tok.slice(0, 6)} (${bank})`,
              color: BANK_COLORS[bank] || "#94a3b8",
              size: 20 + score * 20,
              border: score >= threshold ? "#f43f5e" : "#334155",
            },
          });
        }
      }
      for (const e of r.edges) {
        elements.push({
          data: {
            source: e.src_token,
            target: e.dst_token,
            label: `${e.amount.toFixed(0)}`,
          },
        });
      }
    }

    const cy = cytoscape({
      container: cyRef.current,
      elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            label: "data(label)",
            color: "#e2e8f0",
            "font-size": "9px",
            width: "data(size)",
            height: "data(size)",
            "border-width": 2,
            "border-color": "data(border)",
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": "#475569",
            "target-arrow-color": "#64748b",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
      ],
      layout: { name: "cose", animate: false },
    });
    return () => cy.destroy();
  }, [rings, threshold]);

  if (stateQ.isLoading || ringsQ.isLoading) return <LoadingState message="Loading live radar..." />;
  if (stateQ.error) return <ErrorState error={stateQ.error} />;

  const st = stateQ.data;
  const alerts = alertsQ.data || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Live Cross-Bank Radar</h1>
          <p className="text-sm text-slate-400">
            Real-time replay of held-out test transactions with incremental BEE scoring and ring assembly.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
          >
            {(runsQ.data || []).map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id}
              </option>
            ))}
          </select>
          <select
            value={speed}
            onChange={(e) => setSpeed(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
          >
            {["1x", "10x", "100x", "max"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-300">
            Thr {threshold.toFixed(2)}
            <input
              type="range"
              min="0.2"
              max="0.8"
              step="0.05"
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={localOnly}
              onChange={(e) => setLocalOnly(e.target.checked)}
            />
            Local-only mode
          </label>
          <button
            onClick={() => startMut.mutate()}
            disabled={startMut.isPending}
            className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
          >
            Start replay
          </button>
          <button
            onClick={() => stopMut.mutate()}
            className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            Stop
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-lg border border-slate-800 bg-slate-900/60 p-3">
          {rings.length === 0 ? (
            <EmptyState title="No cross-bank rings assembled yet. Click Start replay to stream test transactions." />
          ) : (
            <div ref={cyRef} className="h-[420px] w-full rounded bg-slate-950/80" />
          )}
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-white">Alert Feed ({alerts.length})</h2>
          {alerts.length === 0 ? (
            <EmptyState title="No alerts raised yet." />
          ) : (
            <div className="max-h-[380px] space-y-2 overflow-y-auto pr-1">
              {alerts.map((a) => (
                <Link
                  key={a.id}
                  to={`/rings/${a.ring_id}`}
                  className="block rounded border border-slate-800 bg-slate-950/70 p-2.5 text-xs hover:border-emerald-700"
                >
                  <div className="flex items-center justify-between font-mono text-emerald-300">
                    <span>{a.ring_id}</span>
                    <span>{a.latency_ms.toFixed(1)} ms</span>
                  </div>
                  <div className="mt-1 text-slate-300">
                    {a.banks.join(", ")} • {a.num_accounts} accts • score {a.ring_score.toFixed(3)}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      {st && (
        <div className="grid grid-cols-2 gap-4 rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs md:grid-cols-5">
          <div>
            <span className="text-slate-400">Status: </span>
            <span className="font-semibold text-white">{st.status}</span>
          </div>
          <div>
            <span className="text-slate-400">Events: </span>
            <span className="font-semibold text-white">{st.events_processed.toLocaleString()}</span>
          </div>
          <div>
            <span className="text-slate-400">Alerts / Rings: </span>
            <span className="font-semibold text-rose-400">
              {st.alerts_count} / {rings.length}
            </span>
          </div>
          <div>
            <span className="text-slate-400">Latency p50 / p95 / p99: </span>
            <span className="font-mono text-emerald-300">
              {st.latency_ms.p50.toFixed(1)} / {st.latency_ms.p95.toFixed(1)} / {st.latency_ms.p99.toFixed(1)} ms
            </span>
          </div>
          <div>
            <span className="text-slate-400">Rate: </span>
            <span className="font-mono text-white">{(st.events_per_sec ?? 0).toFixed(1)} ev/s</span>
          </div>
        </div>
      )}
    </div>
  );
}
