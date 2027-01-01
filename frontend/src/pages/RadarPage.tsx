import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Pause, Play, Square } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiFetch, RingCandidate, TrainingRun } from "../api";
import { StageEdge, StageNode } from "../components/stage/NetworkCanvas";
import { Stage } from "../components/stage/Stage";
import { BankChip, StatusPill } from "../components/ui/Badges";
import { Button, SegmentedControl } from "../components/ui/Button";
import { ErrorState, Select, Skeleton, Slider, Toggle } from "../components/ui/Controls";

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

interface BenchmarkResults {
  stream_eval?: {
    federated?: { rings_count?: number };
    local_only?: { rings_count?: number };
  };
}

export function RadarPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [runId, setRunId] = useState("bee_eps8_42");
  const [speed, setSpeed] = useState<"1x" | "10x" | "100x" | "max">("max");
  const [threshold, setThreshold] = useState(0.35);
  const [localOnly, setLocalOnly] = useState(false);
  const [feedOpen, setFeedOpen] = useState(true);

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
  const benchQ = useQuery({
    queryKey: ["benchmark-results"],
    queryFn: () => apiFetch<BenchmarkResults>("/benchmark/results"),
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
  const alerts = alertsQ.data || [];

  const { stageNodes, stageEdges, aboveThrCount } = useMemo(() => {
    const nodeMap = new Map<string, StageNode>();
    const edgeList: StageEdge[] = [];
    for (const r of rings.slice(0, 14)) {
      for (const tok of r.accounts) {
        if (!nodeMap.has(tok)) {
          const score = r.node_scores?.[tok] ?? 0.5;
          nodeMap.set(tok, {
            id: tok,
            bank: r.node_banks?.[tok] || "bank_0",
            score,
            flagged: score >= threshold,
            ringId: r.ring_id,
            reason: `Ring score ${r.ring_score.toFixed(3)}`,
          });
        }
      }
      for (let i = 0; i < r.edges.length; i++) {
        const e = r.edges[i];
        edgeList.push({
          id: `${r.ring_id}_${i}`,
          source: e.src_token,
          target: e.dst_token,
          srcBank: e.src_bank,
          dstBank: e.dst_bank,
          amount: e.amount,
          timestampSec: e.timestamp_sec,
        });
      }
    }
    const allNodes = Array.from(nodeMap.values());
    return {
      stageNodes: allNodes,
      stageEdges: edgeList,
      aboveThrCount: allNodes.filter((n) => n.flagged).length,
    };
  }, [rings, threshold]);

  if (stateQ.isLoading || ringsQ.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-14 w-1/3" />
        <Skeleton className="h-[560px] w-full" />
      </div>
    );
  }
  if (stateQ.error) return <ErrorState error={stateQ.error} onRetry={() => stateQ.refetch()} />;

  const st = stateQ.data;
  const isRunning = st?.status === "RUNNING";
  const fedFound = benchQ.data?.stream_eval?.federated?.rings_count;
  const locFound = benchQ.data?.stream_eval?.local_only?.rings_count;
  const missedDelta =
    fedFound != null && locFound != null ? Math.max(0, fedFound - locFound) : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="page-title">Cross-bank radar</h1>
            {isRunning && <StatusPill label="LIVE" tone="danger" />}
          </div>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Follow the money across every bank at once.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="accent"
            size="sm"
            loading={startMut.isPending}
            onClick={() => startMut.mutate()}
          >
            {isRunning ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            Start replay
          </Button>
          <Button variant="secondary" size="sm" onClick={() => stopMut.mutate()}>
            <Square className="h-3.5 w-3.5" />
            Stop
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setFeedOpen((v) => !v)}>
            {feedOpen ? "Hide feed" : `Alert feed (${alerts.length})`}
          </Button>
        </div>
      </div>

      {/* Full-Bleed Dark Stage */}
      <Stage
        nodes={stageNodes}
        edges={stageEdges}
        heightClass="h-[580px]"
        onSelectNode={(n) => n.ringId && navigate(`/rings/${n.ringId}`)}
        topLeftSlot={
          <div className="w-64 space-y-3 rounded-2xl border border-[var(--stage-line)] bg-[var(--stage-surface)] p-4 text-[var(--stage-ink)] backdrop-blur-md shadow-[var(--shadow-float)]">
            <Select
              label="Model Run"
              darkSurface
              value={runId}
              onChange={setRunId}
              options={(runsQ.data || [{ run_id: "bee_eps8_42" }]).map((r) => ({
                value: r.run_id,
                label: r.run_id,
              }))}
            />
            <div>
              <div className="mb-1.5 text-[12px] font-semibold text-[var(--stage-ink-2)]">Replay Speed</div>
              <SegmentedControl
                options={[
                  { value: "1x", label: "1x" },
                  { value: "10x", label: "10x" },
                  { value: "100x", label: "100x" },
                  { value: "max", label: "Max" },
                ]}
                value={speed}
                onChange={setSpeed}
              />
            </div>
            <Slider
              label={`Threshold (${aboveThrCount} flagged)`}
              darkSurface
              value={threshold}
              min={0.2}
              max={0.8}
              step={0.05}
              format={(v) => v.toFixed(2)}
              onChange={setThreshold}
            />
            <Toggle
              label="Local-only mode"
              darkSurface
              checked={localOnly}
              onChange={setLocalOnly}
              title="Disable Boundary Embedding Exchange to compare single-bank visibility"
            />
          </div>
        }
        topRightSlot={
          feedOpen && (
            <div className="w-80 max-h-[430px] flex flex-col rounded-2xl border border-[var(--stage-line)] bg-[var(--stage-surface)] p-4 text-[var(--stage-ink)] backdrop-blur-md shadow-[var(--shadow-float)]">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-[13px] font-bold">Alert Feed</span>
                <span className="font-mono text-[12px] text-[var(--stage-ink-2)]">{alerts.length}</span>
              </div>
              {alerts.length === 0 ? (
                <div className="py-6 text-center text-[13px] text-[var(--stage-ink-2)]">
                  No alerts raised yet.
                </div>
              ) : (
                <div className="space-y-2 overflow-y-auto pr-1">
                  {alerts.slice(0, 20).map((a) => (
                    <Link
                      key={a.id}
                      to={`/rings/${a.ring_id}`}
                      className="block rounded-xl border border-white/10 bg-white/5 p-3 transition hover:border-[var(--accent)]"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-[12px] font-semibold text-[var(--accent)]">
                          {a.ring_id}
                        </span>
                        <span className="font-mono text-[12px] text-[var(--teal)]">
                          {a.latency_ms.toFixed(1)} ms
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {a.banks.map((b) => (
                          <BankChip key={b} bankId={b} />
                        ))}
                      </div>
                      <div className="mt-1.5 flex items-center justify-between text-[12px] text-[var(--stage-ink-2)]">
                        <span className="tabular-nums">
                          {a.num_accounts} accts · {a.amount_at_risk.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                        </span>
                        <ChevronRight className="h-3.5 w-3.5" />
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          )
        }
      />

      {st && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-[20px] border border-[var(--line)] bg-[var(--card)] px-5 py-3 text-[13px] shadow-[var(--shadow-card)]">
          <div>
            <span className="text-[var(--ink-2)]">Events: </span>
            <span className="font-mono font-bold tabular-nums text-[var(--ink)]">
              {st.events_processed.toLocaleString()}
            </span>
          </div>
          <div>
            <span className="text-[var(--ink-2)]">Rate: </span>
            <span className="font-mono font-bold tabular-nums text-[var(--ink)]">
              {(st.events_per_sec ?? 0).toFixed(1)} ev/s
            </span>
          </div>
          <div>
            <span className="text-[var(--ink-2)]">Latency p50 / p95 / p99: </span>
            <span className="font-mono font-bold tabular-nums text-[var(--teal-ink)]">
              {st.latency_ms.p50.toFixed(1)} / {st.latency_ms.p95.toFixed(1)} / {st.latency_ms.p99.toFixed(1)} ms
            </span>
          </div>
          {missedDelta !== null && (
            <div>
              <span className="text-[var(--ink-2)]">Found by Fed, missed by Local: </span>
              <span className="font-mono font-bold text-[var(--accent-ink)]">{missedDelta}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
