import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowUpRight, Lock, Network, Play, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch, HealthResponse, RingCandidate, TrainingRun } from "../api";
import {
  CHART_AXIS_PROPS,
  CHART_GRID_PROPS,
  CHART_TOOLTIP_WRAPPER,
  ChartTooltipCard,
  renderHatchedDefs,
} from "../components/charts/ChartTheme";
import { StageEdge, StageNode } from "../components/stage/NetworkCanvas";
import { Stage } from "../components/stage/Stage";
import { BankChip, CopyableToken, ProgressBar, StatusPill, getBankColorVar } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card, HeroTile, StatTile } from "../components/ui/Card";
import { EmptyState, ErrorState, Skeleton, Stepper } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

interface DatasetsResponse {
  dataset: string;
  manifest: Record<string, unknown> | null;
  profile: {
    row_count: number;
    unique_accounts: number;
    unique_banks: number;
    illicit_ratio: number;
    cross_bank_share: number;
  } | null;
  partition: {
    num_banks: number;
    banks: Record<
      string,
      {
        bank_id: string;
        num_nodes: number;
        boundary_accounts: number;
      }
    >;
  } | null;
}

interface BenchmarkSummary {
  summary: {
    groups: Array<{
      group: string;
      label: string;
      epsilon: string;
      metrics: Record<string, { mean: number; std: number }>;
    }>;
  } | null;
}

interface StreamState {
  status: string;
  events_processed: number;
  latency_ms: { p50: number; p95: number; p99: number };
}

interface AlertRow {
  id: number;
  ring_id: string;
  banks: string[];
  num_accounts: number;
  amount_at_risk: number;
  ring_score: number;
  latency_ms: number;
  timestamp_sec: number;
}

export function OverviewPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [pipelineLogs, setPipelineLogs] = useState<string[]>([]);
  const [running, setRunning] = useState(false);

  const dataQ = useQuery({ queryKey: ["datasets"], queryFn: () => apiFetch<DatasetsResponse>("/datasets") });
  const healthQ = useQuery({ queryKey: ["health"], queryFn: () => apiFetch<HealthResponse>("/health") });
  const runsQ = useQuery({ queryKey: ["training-runs"], queryFn: () => apiFetch<TrainingRun[]>("/training/runs") });
  const benchQ = useQuery({ queryKey: ["benchmark-results"], queryFn: () => apiFetch<BenchmarkSummary>("/benchmark/results") });
  const streamQ = useQuery({ queryKey: ["stream-state"], queryFn: () => apiFetch<StreamState>("/stream/state") });
  const ringsQ = useQuery({ queryKey: ["rings"], queryFn: () => apiFetch<RingCandidate[]>("/rings?limit=20") });
  const alertsQ = useQuery({ queryKey: ["alerts"], queryFn: () => apiFetch<AlertRow[]>("/alerts?limit=20") });

  async function runFullPipeline() {
    setRunning(true);
    setPipelineLogs(["Queueing full RingRadar pipeline..."]);
    try {
      await apiFetch("/data/prepare", { method: "POST", body: JSON.stringify({ num_banks: 4 }) });
      setPipelineLogs((p) => [...p, "1. Partition & feature extraction queued."]);
      await apiFetch("/benchmark/run", { method: "POST" });
      setPipelineLogs((p) => [...p, "2. Benchmark comparison queued."]);
      await apiFetch("/privacy/attack", { method: "POST" });
      setPipelineLogs((p) => [...p, "3. Privacy leakage attacks queued."]);
      await qc.invalidateQueries();
    } catch (e) {
      setPipelineLogs((p) => [...p, `Error: ${e instanceof Error ? e.message : String(e)}`]);
    } finally {
      setRunning(false);
    }
  }

  const rings = ringsQ.data || [];
  const { stageNodes, stageEdges } = useMemo(() => {
    const nMap = new Map<string, StageNode>();
    const eList: StageEdge[] = [];
    for (const r of rings.slice(0, 10)) {
      for (const tok of r.accounts) {
        if (!nMap.has(tok)) {
          const score = r.node_scores?.[tok] ?? 0.5;
          nMap.set(tok, {
            id: tok,
            bank: r.node_banks?.[tok] || "bank_0",
            score,
            flagged: score >= 0.35,
            ringId: r.ring_id,
          });
        }
      }
      r.edges.forEach((e, idx) =>
        eList.push({
          id: `${r.ring_id}_${idx}`,
          source: e.src_token,
          target: e.dst_token,
          srcBank: e.src_bank,
          dstBank: e.dst_bank,
          amount: e.amount,
        })
      );
    }
    return { stageNodes: Array.from(nMap.values()), stageEdges: eList };
  }, [rings]);

  if (dataQ.isLoading || runsQ.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-5 md:grid-cols-12">
        <Skeleton className="md:col-span-4 h-72" />
        <Skeleton className="md:col-span-4 h-72" />
        <Skeleton className="md:col-span-4 h-72" />
        <Skeleton className="md:col-span-12 h-64" />
      </div>
    );
  }
  if (dataQ.error) return <ErrorState error={dataQ.error} onRetry={() => dataQ.refetch()} />;

  const profile = dataQ.data?.profile;
  const banks = dataQ.data?.partition?.banks ? Object.values(dataQ.data.partition.banks) : [];
  const runs = runsQ.data || [];
  const localRuns = runs.filter((r) => r.mode === "local");
  const fedRuns = runs.filter((r) => r.mode === "federated");

  const groups = benchQ.data?.summary?.groups || [];
  const localGroup = groups.find((g) => g.group === "local");
  const beeGroup = groups.find((g) => g.group === "bee_eps8") || groups.find((g) => g.group === "bee_nodp");

  const localPr = localGroup?.metrics.pr_auc.mean ?? null;
  const beePr = beeGroup?.metrics.pr_auc.mean ?? null;
  const prDeltaPct = localPr && beePr ? ((beePr - localPr) / localPr) * 100 : null;

  const perfChartData =
    localGroup && beeGroup
      ? [
          { metric: "AUC", local: localGroup.metrics.auc_roc.mean, fed: beeGroup.metrics.auc_roc.mean },
          { metric: "PR-AUC", local: localGroup.metrics.pr_auc.mean, fed: beeGroup.metrics.pr_auc.mean },
          { metric: "P@R10", local: localGroup.metrics.p_at_r10.mean, fed: beeGroup.metrics.p_at_r10.mean },
          { metric: "F1", local: localGroup.metrics.f1.mean, fed: beeGroup.metrics.f1.mean },
        ]
      : [];

  const steps = [
    { label: "Data downloaded", detail: dataQ.data?.dataset || "Pending", done: Boolean(dataQ.data?.manifest) },
    { label: "Partitioned into banks", detail: `${banks.length} shards`, done: banks.length >= 3 },
    { label: "Local baseline", detail: `${localRuns.length} runs`, done: localRuns.length > 0 },
    { label: "Federated BEE+DP", detail: `${fedRuns.length} runs`, done: fedRuns.length > 0 },
    { label: "Benchmarked", detail: groups.length ? "Verified" : "Pending", done: groups.length > 0 },
    {
      label: "Live replay",
      detail: `${(streamQ.data?.events_processed ?? 0).toLocaleString()} events`,
      done: (streamQ.data?.events_processed ?? 0) > 0,
    },
  ];
  const doneCount = steps.filter((s) => s.done).length;

  const alertCols: Array<ColumnDef<AlertRow>> = [
    { key: "ring", header: "Ring ID", render: (r) => <CopyableToken token={r.ring_id} /> },
    {
      key: "banks",
      header: "Banks",
      render: (r) => (
        <div className="flex flex-wrap gap-1">
          {r.banks.map((b) => (
            <BankChip key={b} bankId={b} />
          ))}
        </div>
      ),
    },
    { key: "accts", header: "Accts", align: "right", render: (r) => <span className="font-mono">{r.num_accounts}</span> },
    {
      key: "amt",
      header: "Amount at Risk",
      align: "right",
      render: (r) => (
        <span className="font-mono font-semibold">
          {r.amount_at_risk.toLocaleString(undefined, { maximumFractionDigits: 0 })}
        </span>
      ),
    },
    {
      key: "lat",
      header: "Latency",
      align: "right",
      render: (r) => <span className="font-mono text-[var(--teal-ink)]">{r.latency_ms.toFixed(1)} ms</span>,
    },
    {
      key: "status",
      header: "Severity",
      render: (r) => <StatusPill label={`Score ${r.ring_score.toFixed(2)}`} tone="danger" />,
    },
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="page-title">Good morning, Consortium Operator</h1>
        <p className="mt-1 text-[15px] text-[var(--ink-2)]">
          Monitor cross-bank mule-ring detection, federated privacy budget, and live alerts.
        </p>
      </div>

      {/* Row 1: 12-col Bento */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left (4): Cross-bank detection + Bank wallets */}
        <Card className="lg:col-span-4" title="Cross-bank detection" subtitle="Assembled rings in latest replay">
          <div className="hero-number text-[var(--ink)]">{rings.length > 0 ? rings.length : "—"}</div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button variant="primary" size="sm" loading={running} onClick={runFullPipeline}>
              <Play className="h-3.5 w-3.5" />
              Run full pipeline
            </Button>
            <Button variant="secondary" size="sm" onClick={() => navigate("/radar")}>
              Open Live Radar
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-2.5">
            {banks.map((b) => {
              const ok = healthQ.data?.banks?.[b.bank_id]?.status === "ok";
              const bShare = b.num_nodes > 0 ? (b.boundary_accounts / b.num_nodes) * 100 : 0;
              return (
                <Link
                  key={b.bank_id}
                  to={`/banks/${b.bank_id}`}
                  className="rounded-2xl border border-[var(--line)] bg-[var(--card-muted)]/60 p-3 transition hover:border-[var(--line-strong)]"
                >
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 font-mono text-[12px] font-semibold text-[var(--ink)]">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: `var(${getBankColorVar(b.bank_id)})` }}
                      />
                      {b.bank_id}
                    </span>
                    <span className={`h-2 w-2 rounded-full ${ok ? "bg-[var(--teal)]" : "bg-[var(--crimson)]"}`} />
                  </div>
                  <div className="mt-1.5 font-mono text-[14px] font-bold tabular-nums text-[var(--ink)]">
                    {b.num_nodes.toLocaleString()}
                  </div>
                  <div className="text-[12px] text-[var(--ink-2)]">{bShare.toFixed(1)}% boundary</div>
                </Link>
              );
            })}
          </div>
        </Card>

        {/* Middle (4): 2x2 Tile Cluster */}
        <div className="grid grid-cols-2 gap-4 lg:col-span-4">
          <HeroTile
            label="Federated PR-AUC"
            value={beePr !== null ? beePr.toFixed(4) : "—"}
            delta={prDeltaPct !== null ? `+${prDeltaPct.toFixed(1)}% vs Local` : undefined}
            caption={beeGroup ? `ε = ${beeGroup.epsilon}` : "No benchmark yet"}
            icon={<ShieldAlert className="h-4 w-4" />}
          />
          <StatTile
            label="Median Latency"
            value={streamQ.data?.latency_ms?.p50 ? `${streamQ.data.latency_ms.p50.toFixed(1)}ms` : null}
            delta={streamQ.data?.latency_ms?.p95 ? `p95 ${streamQ.data.latency_ms.p95.toFixed(1)}ms` : undefined}
            deltaTone="good"
            emptyReason="No replay yet"
            icon={<Activity className="h-4 w-4" />}
          />
          <StatTile
            label="Privacy Budget ε"
            value={beeGroup ? beeGroup.epsilon : null}
            delta="RDP verified"
            deltaTone="good"
            emptyReason="No BEE run yet"
            icon={<Lock className="h-4 w-4" />}
          />
          <StatTile
            label="Cross-Bank Share"
            value={profile ? `${(profile.cross_bank_share * 100).toFixed(1)}%` : null}
            delta={profile ? `${profile.row_count.toLocaleString()} tx` : undefined}
            emptyReason="No dataset profile"
            icon={<Network className="h-4 w-4" />}
          />
        </div>

        {/* Right (4): Detection Performance Chart */}
        <Card className="lg:col-span-4" title="Detection performance" subtitle="Single-bank vs Federated BEE">
          {perfChartData.length === 0 ? (
            <EmptyState
              message="No benchmark summary yet."
              action={
                <Button size="sm" onClick={() => navigate("/benchmark")}>
                  Go to Benchmark
                </Button>
              }
            />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={perfChartData}>
                  {renderHatchedDefs()}
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="metric" {...CHART_AXIS_PROPS} />
                  <YAxis {...CHART_AXIS_PROPS} />
                  <Tooltip content={<ChartTooltipCard />} wrapperStyle={CHART_TOOLTIP_WRAPPER} />
                  <Bar dataKey="local" name="Single-bank" fill="var(--ink)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="fed" name="Federated BEE" fill="url(#hatched-orange)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Row 2: Pipeline Status (4) + Recent Activity (8) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-4" title="Pipeline status" subtitle={`${doneCount} of ${steps.length} stages complete`}>
          <div className="mb-4">
            <ProgressBar value={doneCount} max={steps.length} />
          </div>
          <Stepper steps={steps} />
          {pipelineLogs.length > 0 && (
            <div className="mt-4 rounded-xl bg-[var(--card-muted)] p-3 font-mono text-[12px] text-[var(--ink-2)]">
              {pipelineLogs.map((l, i) => (
                <div key={i}>{l}</div>
              ))}
            </div>
          )}
        </Card>

        <Card className="lg:col-span-8" title="Recent activity" subtitle="Latest cross-bank ring alerts">
          <DataTable
            data={(alertsQ.data || []).slice(0, 6)}
            columns={alertCols}
            rowKey={(r) => String(r.id)}
            searchable
            searchPlaceholder="Search ring or bank..."
            searchFilter={(r, q) =>
              r.ring_id.toLowerCase().includes(q) || r.banks.some((b) => b.toLowerCase().includes(q))
            }
            onRowClick={(r) => navigate(`/rings/${r.ring_id}`)}
            empty={
              <EmptyState
                message="No live alerts yet. Start a replay in Live Radar."
                action={
                  <Button size="sm" onClick={() => navigate("/radar")}>
                    Open Live Radar
                  </Button>
                }
              />
            }
          />
        </Card>
      </div>

      {/* Row 3: Dark Stage Preview Strip (12) */}
      <Card
        title="Cross-Bank Alert Graph Preview"
        subtitle="Live topology from the latest replay"
        action={
          <Button variant="secondary" size="sm" onClick={() => navigate("/radar")}>
            Open Live Radar →
          </Button>
        }
      >
        <Stage
          nodes={stageNodes}
          edges={stageEdges}
          heightClass="h-[280px]"
          onSelectNode={(n) => n.ringId && navigate(`/rings/${n.ringId}`)}
        />
      </Card>
    </div>
  );
}
