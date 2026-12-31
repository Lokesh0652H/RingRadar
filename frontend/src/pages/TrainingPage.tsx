import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, TrainingRun } from "../api";
import {
  CHART_AXIS_PROPS,
  CHART_GRID_PROPS,
  CHART_TOOLTIP_WRAPPER,
  ChartTooltipCard,
} from "../components/charts/ChartTheme";
import { StatusPill } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, Select, Skeleton, Slider, Tooltip as UiTooltip } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

export function TrainingPage() {
  const qc = useQueryClient();
  const [mode, setMode] = useState("federated");
  const [modelType, setModelType] = useState("graphsage");
  const [rounds, setRounds] = useState(10);
  const [localEpochs, setLocalEpochs] = useState(2);
  const [hiddenDim, setHiddenDim] = useState(64);
  const [embedDim, setEmbedDim] = useState(16);
  const [lr, setLr] = useState(0.005);
  const [epsilon, setEpsilon] = useState(4.0);
  const [seed, setSeed] = useState(42);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const runsQ = useQuery({
    queryKey: ["training-runs"],
    queryFn: () => apiFetch<TrainingRun[]>("/training/runs"),
    refetchInterval: 5000,
  });

  const startMut = useMutation({
    mutationFn: () =>
      apiFetch("/training/runs", {
        method: "POST",
        body: JSON.stringify({
          mode,
          model_type: modelType,
          rounds,
          local_epochs: localEpochs,
          hidden_dim: hiddenDim,
          embed_dim: embedDim,
          lr,
          epsilon,
          seed,
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["training-runs"] }),
  });

  if (runsQ.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-12 gap-5">
          <Skeleton className="col-span-12 lg:col-span-4 h-96" />
          <Skeleton className="col-span-12 lg:col-span-8 h-96" />
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (runsQ.error) return <ErrorState error={runsQ.error} onRetry={() => runsQ.refetch()} />;

  const runs = runsQ.data || [];
  const activeDetailId =
    selectedIds[0] || runs.find((r) => (r.metrics?.rounds?.length ?? r.rounds?.length ?? 0) > 0)?.run_id;
  const activeDetail = runs.find((r) => r.run_id === activeDetailId);
  const roundRows = activeDetail?.metrics?.rounds || activeDetail?.rounds || [];

  const toggleRun = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [id, ...prev].slice(0, 2)));
  };

  const columns: ColumnDef<TrainingRun>[] = [
    {
      key: "run_id",
      header: "Run ID",
      render: (r) => <span className="font-mono font-semibold text-[var(--ink)]">{r.run_id}</span>,
    },
    {
      key: "mode",
      header: "Mode",
      render: (r) => <span className="text-xs font-medium uppercase text-[var(--ink-2)]">{r.mode}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusPill
          label={r.status}
          tone={r.status === "completed" ? "ok" : r.status === "failed" ? "danger" : "pending"}
        />
      ),
    },
    {
      key: "auc_roc",
      header: "AUC-ROC",
      align: "right",
      render: (r) => (
        <span className="font-mono tabular-nums">
          {r.metrics?.pooled_test_metrics?.auc_roc != null
            ? r.metrics.pooled_test_metrics.auc_roc.toFixed(4)
            : "—"}
        </span>
      ),
    },
    {
      key: "pr_auc",
      header: "PR-AUC",
      align: "right",
      render: (r) => (
        <span className="font-mono font-semibold tabular-nums text-[var(--ink)]">
          {r.metrics?.pooled_test_metrics?.pr_auc != null
            ? r.metrics.pooled_test_metrics.pr_auc.toFixed(4)
            : "—"}
        </span>
      ),
    },
    {
      key: "p_at_r10",
      header: "P@10%R",
      align: "right",
      render: (r) => (
        <span className="font-mono tabular-nums">
          {r.metrics?.pooled_test_metrics?.p_at_r10 != null
            ? r.metrics.pooled_test_metrics.p_at_r10.toFixed(4)
            : "—"}
        </span>
      ),
    },
    {
      key: "f1",
      header: "F1",
      align: "right",
      render: (r) => (
        <span className="font-mono tabular-nums">
          {r.metrics?.pooled_test_metrics?.f1 != null ? r.metrics.pooled_test_metrics.f1.toFixed(4) : "—"}
        </span>
      ),
    },
  ];

  const inputClass =
    "mt-1 w-full rounded-xl border border-[var(--line)] bg-[var(--card-muted)] px-3 py-2 text-sm font-mono text-[var(--ink)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]";

  return (
    <div className="space-y-5">
      <div>
        <h1 className="page-title">Training Lab</h1>
        <p className="mt-1 text-[15px] text-[var(--ink-2)]">
          Launch FedAvg or RingRadar BEE+DP runs across bank services and inspect round convergence.
        </p>
      </div>

      <div className="grid grid-cols-12 gap-5">
        {/* Grouped Hyperparameter Form */}
        <Card
          className="col-span-12 lg:col-span-4"
          title="Run Configuration"
          subtitle="Hyperparameters & DP budget"
        >
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <Select
                label="Mode"
                value={mode}
                onChange={setMode}
                options={[
                  { value: "federated", label: "Federated (BEE+DP)" },
                  { value: "fedavg", label: "FedAvg (No BEE)" },
                ]}
              />
              <Select
                label="Model"
                value={modelType}
                onChange={setModelType}
                options={[
                  { value: "graphsage", label: "GraphSAGE" },
                  { value: "gat", label: "GAT" },
                ]}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="Federated communication rounds">
                  <span>Rounds</span>
                </UiTooltip>
                <input
                  type="number"
                  value={rounds}
                  onChange={(e) => setRounds(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="Local training epochs per round at each bank">
                  <span>Local Epochs</span>
                </UiTooltip>
                <input
                  type="number"
                  value={localEpochs}
                  onChange={(e) => setLocalEpochs(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="GNN hidden channel width">
                  <span>Hidden Dim</span>
                </UiTooltip>
                <input
                  type="number"
                  value={hiddenDim}
                  onChange={(e) => setHiddenDim(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="Compressed boundary embedding dimension">
                  <span>Embed Dim</span>
                </UiTooltip>
                <input
                  type="number"
                  value={embedDim}
                  onChange={(e) => setEmbedDim(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="AdamW learning rate">
                  <span>Learning Rate</span>
                </UiTooltip>
                <input
                  type="number"
                  step="0.001"
                  value={lr}
                  onChange={(e) => setLr(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
              <label className="block text-xs font-medium text-[var(--ink-2)]">
                <UiTooltip text="Deterministic random seed">
                  <span>Seed</span>
                </UiTooltip>
                <input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                  className={inputClass}
                />
              </label>
            </div>

            <Slider
              label="Privacy Budget (ε)"
              value={epsilon}
              min={1}
              max={8}
              step={1}
              format={(v) => `ε = ${v}`}
              onChange={setEpsilon}
            />

            <Button
              variant="primary"
              className="w-full"
              loading={startMut.isPending}
              onClick={() => startMut.mutate()}
            >
              <Play className="h-4 w-4" />
              Start training
            </Button>
          </div>
        </Card>

        {/* 2x2 Live Chart Grid */}
        <div className="col-span-12 grid grid-cols-12 gap-5 lg:col-span-8">
          {roundRows.length === 0 ? (
            <div className="col-span-12">
              <EmptyState
                message="Select a completed run below or start a new training run to inspect round-by-round convergence."
              />
            </div>
          ) : (
            <>
              <Card
                className="col-span-12 md:col-span-6"
                title="Train Loss"
                subtitle={activeDetail?.run_id}
              >
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={roundRows}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="round_num" {...CHART_AXIS_PROPS} />
                      <YAxis {...CHART_AXIS_PROPS} />
                      <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                      <Line
                        type="monotone"
                        dataKey="avg_train_loss"
                        name="Loss"
                        stroke="var(--accent)"
                        strokeWidth={2}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card
                className="col-span-12 md:col-span-6"
                title="Validation PR-AUC"
                subtitle={activeDetail?.run_id}
              >
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={roundRows}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="round_num" {...CHART_AXIS_PROPS} />
                      <YAxis {...CHART_AXIS_PROPS} />
                      <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                      <Line
                        type="monotone"
                        dataKey="val_pr_auc"
                        name="PR-AUC"
                        stroke="var(--teal)"
                        strokeWidth={2}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card
                className="col-span-12 md:col-span-6"
                title="Validation AUC-ROC"
                subtitle={activeDetail?.run_id}
              >
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={roundRows}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="round_num" {...CHART_AXIS_PROPS} />
                      <YAxis {...CHART_AXIS_PROPS} />
                      <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                      <Line
                        type="monotone"
                        dataKey="val_auc_roc"
                        name="AUC-ROC"
                        stroke="var(--bank-0)"
                        strokeWidth={2}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card
                className="col-span-12 md:col-span-6"
                title="Cumulative ε Spent"
                subtitle={activeDetail?.run_id}
              >
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={roundRows}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="round_num" {...CHART_AXIS_PROPS} />
                      <YAxis {...CHART_AXIS_PROPS} />
                      <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                      <Line
                        type="monotone"
                        dataKey="epsilon_spent"
                        name="ε spent"
                        stroke="var(--ink)"
                        strokeWidth={2}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </>
          )}
        </div>
      </div>

      {/* Stored Runs Table */}
      <Card
        title="Stored Training Runs"
        subtitle={`${runs.length} runs recorded • select a row to inspect curves`}
      >
        {runs.length === 0 ? (
          <EmptyState message="No training run yet. Configure hyperparameters above and click Start training." />
        ) : (
          <DataTable
            data={runs}
            columns={columns}
            rowKey={(r) => r.run_id}
            selectable
            selectedKeys={new Set(selectedIds)}
            onToggleSelect={toggleRun}
            onRowClick={(r) => setSelectedIds([r.run_id])}
            searchable
            searchPlaceholder="Search run ID or mode..."
            searchFilter={(r, q) =>
              r.run_id.toLowerCase().includes(q) || r.mode.toLowerCase().includes(q)
            }
          />
        )}
      </Card>
    </div>
  );
}
