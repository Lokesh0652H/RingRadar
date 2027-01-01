import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Play } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../api";
import {
  CHART_AXIS_PROPS,
  CHART_GRID_PROPS,
  CHART_TOOLTIP_WRAPPER,
  ChartTooltipCard,
  renderHatchedDefs,
} from "../components/charts/ChartTheme";
import { StatusPill } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, Skeleton } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

interface BenchmarkGroup {
  group: string;
  label: string;
  epsilon: string;
  leakage_score: number | null;
  metrics: Record<string, { mean: number; std: number }>;
  bootstrap_ci_seed42?: Record<string, { mean: number; ci_low: number; ci_high: number }>;
}

interface BenchmarkResponse {
  status: { status: string; message: string };
  summary: {
    dataset: string;
    groups: BenchmarkGroup[];
  } | null;
}

export function BenchmarkPage() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["benchmark-results"],
    queryFn: () => apiFetch<BenchmarkResponse>("/benchmark/results"),
    refetchInterval: 5000,
  });

  const runMut = useMutation({
    mutationFn: () => apiFetch("/benchmark/run", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["benchmark-results"] }),
  });

  if (q.isLoading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  const summary = q.data?.summary;
  const groups = summary?.groups || [];
  const localGrp = groups.find((g) => g.group === "local");
  const bestFedGrp = groups.find((g) => g.group === "bee_nodp") || groups.find((g) => g.group === "bee_eps8");

  const bestPr = groups.length ? Math.max(...groups.map((g) => g.metrics.pr_auc.mean)) : 0;
  const bestAuc = groups.length ? Math.max(...groups.map((g) => g.metrics.auc_roc.mean)) : 0;
  const bestP10 = groups.length ? Math.max(...groups.map((g) => g.metrics.p_at_r10.mean)) : 0;

  const barData = groups.map((g) => ({
    name: g.group,
    pr_auc: g.metrics.pr_auc.mean,
    auc_roc: g.metrics.auc_roc.mean,
  }));

  const epsCurve = groups
    .filter((g) => g.group.startsWith("bee_"))
    .map((g) => ({
      eps: g.epsilon,
      auc_roc: g.metrics.auc_roc.mean,
      pr_auc: g.metrics.pr_auc.mean,
    }))
    .reverse();

  const cols: Array<ColumnDef<BenchmarkGroup>> = [
    { key: "label", header: "Method", render: (g) => <span className="font-semibold text-[var(--ink)]">{g.label}</span> },
    { key: "eps", header: "ε", render: (g) => <span className="font-mono text-[var(--ink-2)]">{g.epsilon}</span> },
    {
      key: "auc",
      header: "AUC-ROC",
      align: "right",
      render: (g) => {
        const isBest = Math.abs(g.metrics.auc_roc.mean - bestAuc) < 1e-4;
        return (
          <span className={`font-mono ${isBest ? "font-bold text-[var(--teal-ink)]" : "text-[var(--ink)]"}`}>
            {g.metrics.auc_roc.mean.toFixed(4)} <span className="text-[var(--ink-3)]">± {g.metrics.auc_roc.std.toFixed(4)}</span>
          </span>
        );
      },
    },
    {
      key: "pr",
      header: "PR-AUC",
      align: "right",
      render: (g) => {
        const isBest = Math.abs(g.metrics.pr_auc.mean - bestPr) < 1e-4;
        return (
          <span className={`font-mono ${isBest ? "font-bold text-[var(--teal-ink)]" : "text-[var(--ink)]"}`}>
            {g.metrics.pr_auc.mean.toFixed(4)} <span className="text-[var(--ink-3)]">± {g.metrics.pr_auc.std.toFixed(4)}</span>
          </span>
        );
      },
    },
    {
      key: "p10",
      header: "P@10% Recall",
      align: "right",
      render: (g) => {
        const isBest = Math.abs(g.metrics.p_at_r10.mean - bestP10) < 1e-4;
        return (
          <span className={`font-mono ${isBest ? "font-bold text-[var(--teal-ink)]" : "text-[var(--ink)]"}`}>
            {g.metrics.p_at_r10.mean.toFixed(4)} <span className="text-[var(--ink-3)]">± {g.metrics.p_at_r10.std.toFixed(4)}</span>
          </span>
        );
      },
    },
    {
      key: "f1",
      header: "F1",
      align: "right",
      render: (g) => (
        <span className="font-mono text-[var(--ink)]">
          {g.metrics.f1.mean.toFixed(4)} <span className="text-[var(--ink-3)]">± {g.metrics.f1.std.toFixed(4)}</span>
        </span>
      ),
    },
    {
      key: "leak",
      header: "Leakage",
      align: "right",
      render: (g) => (
        <span className="font-mono text-[var(--ink-2)]">
          {g.leakage_score === null ? "—" : g.leakage_score.toFixed(4)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Benchmark & ablations</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Dataset is synthetic (HI-Small, UPI-style); results are our own 3-seed measurements and may not transfer to real UPI traffic.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" size="sm" loading={runMut.isPending} onClick={() => runMut.mutate()}>
            <Play className="h-3.5 w-3.5" />
            Run benchmark
          </Button>
          <a
            href="/api/export/report/benchmark"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-[var(--card)] px-4 py-2 text-[13px] font-semibold text-[var(--ink)] hover:bg-[var(--card-muted)]"
          >
            <Download className="h-3.5 w-3.5" />
            Export report (PDF)
          </a>
        </div>
      </div>

      {!summary ? (
        <EmptyState
          message="No benchmark summary yet. Click Run benchmark to evaluate stored runs."
          action={<Button onClick={() => runMut.mutate()}>Run benchmark</Button>}
        />
      ) : (
        <>
          {/* Hero Comparison Card */}
          {localGrp && bestFedGrp && (
            <Card
              title="Headline Comparison (3 Seeds: 42, 43, 44)"
              subtitle="Bootstrap 95% confidence intervals (1,000 resamples on seed 42)"
            >
              <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <div className="rounded-2xl border border-[var(--line)] bg-[var(--card-muted)]/60 p-5">
                  <div className="text-[13px] font-semibold text-[var(--ink-2)]">PR-AUC (Headline Imbalanced Metric)</div>
                  <div className="mt-3 flex flex-wrap items-baseline gap-6">
                    <div>
                      <div className="text-[12px] text-[var(--ink-3)]">Single-bank</div>
                      <div className="hero-number text-[var(--ink)]">{localGrp.metrics.pr_auc.mean.toFixed(4)}</div>
                    </div>
                    <div>
                      <div className="text-[12px] text-[var(--accent-ink)]">Federated BEE</div>
                      <div className="hero-number text-[var(--accent)]">{bestFedGrp.metrics.pr_auc.mean.toFixed(4)}</div>
                    </div>
                    <StatusPill
                      label={`+${(((bestFedGrp.metrics.pr_auc.mean - localGrp.metrics.pr_auc.mean) / localGrp.metrics.pr_auc.mean) * 100).toFixed(1)}%`}
                      tone="ok"
                    />
                  </div>
                  {bestFedGrp.bootstrap_ci_seed42?.pr_auc && (
                    <div className="mt-3 font-mono text-[12px] text-[var(--ink-2)]">
                      95% CI: [{bestFedGrp.bootstrap_ci_seed42.pr_auc.ci_low.toFixed(4)}, {bestFedGrp.bootstrap_ci_seed42.pr_auc.ci_high.toFixed(4)}]
                    </div>
                  )}
                </div>

                <div className="rounded-2xl border border-[var(--line)] bg-[var(--card-muted)]/60 p-5">
                  <div className="text-[13px] font-semibold text-[var(--ink-2)]">Precision at 10% Recall</div>
                  <div className="mt-3 flex flex-wrap items-baseline gap-6">
                    <div>
                      <div className="text-[12px] text-[var(--ink-3)]">Single-bank</div>
                      <div className="hero-number text-[var(--ink)]">{localGrp.metrics.p_at_r10.mean.toFixed(4)}</div>
                    </div>
                    <div>
                      <div className="text-[12px] text-[var(--accent-ink)]">Federated BEE</div>
                      <div className="hero-number text-[var(--accent)]">{bestFedGrp.metrics.p_at_r10.mean.toFixed(4)}</div>
                    </div>
                    <StatusPill
                      label={`+${(((bestFedGrp.metrics.p_at_r10.mean - localGrp.metrics.p_at_r10.mean) / localGrp.metrics.p_at_r10.mean) * 100).toFixed(1)}%`}
                      tone="ok"
                    />
                  </div>
                  {bestFedGrp.bootstrap_ci_seed42?.p_at_r10 && (
                    <div className="mt-3 font-mono text-[12px] text-[var(--ink-2)]">
                      95% CI: [{bestFedGrp.bootstrap_ci_seed42.p_at_r10.ci_low.toFixed(4)}, {bestFedGrp.bootstrap_ci_seed42.p_at_r10.ci_high.toFixed(4)}]
                    </div>
                  )}
                </div>
              </div>
            </Card>
          )}

          <Card title="Full Ablation & Method Table" subtitle="Best value per column highlighted in teal">
            <DataTable data={groups} columns={cols} rowKey={(g) => g.group} />
          </Card>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <Card title="PR-AUC Across Methods" subtitle="Hatched orange highlights federated BEE variants">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={barData}>
                    {renderHatchedDefs()}
                    <CartesianGrid {...CHART_GRID_PROPS} />
                    <XAxis dataKey="name" {...CHART_AXIS_PROPS} />
                    <YAxis {...CHART_AXIS_PROPS} />
                    <Tooltip content={<ChartTooltipCard />} wrapperStyle={CHART_TOOLTIP_WRAPPER} />
                    <Bar dataKey="pr_auc" name="PR-AUC" fill="url(#hatched-orange)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Privacy–Utility Curve" subtitle="PR-AUC across privacy budgets ε ∈ {1, 2, 4, 8, inf}">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={epsCurve}>
                    <CartesianGrid {...CHART_GRID_PROPS} />
                    <XAxis dataKey="eps" padding={{ left: 12, right: 16 }} {...CHART_AXIS_PROPS} />
                    <YAxis yAxisId="left" {...CHART_AXIS_PROPS} domain={[0.015, 0.05]} />
                    <YAxis yAxisId="right" orientation="right" {...CHART_AXIS_PROPS} domain={[0.7, 0.8]} />
                    <Tooltip content={<ChartTooltipCard />} wrapperStyle={CHART_TOOLTIP_WRAPPER} />
                    <Line yAxisId="left" type="monotone" dataKey="pr_auc" name="PR-AUC" stroke="var(--accent)" strokeWidth={2.5} dot={{ r: 4 }} isAnimationActive={false} />
                    <Line yAxisId="right" type="monotone" dataKey="auc_roc" name="AUC-ROC" stroke="var(--teal)" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
