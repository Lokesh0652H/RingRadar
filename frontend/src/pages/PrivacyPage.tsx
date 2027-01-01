import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, ShieldAlert, ShieldCheck, UploadCloud } from "lucide-react";
import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "../api";
import {
  CHART_AXIS_PROPS,
  CHART_GRID_PROPS,
  CHART_TOOLTIP_WRAPPER,
  ChartTooltipCard,
  renderHatchedDefs,
} from "../components/charts/ChartTheme";
import { StatusPill } from "../components/ui/Badges";
import { Button, SegmentedControl } from "../components/ui/Button";
import { Card, StatTile } from "../components/ui/Card";
import { EmptyState, ErrorState, Skeleton } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

interface LeakageRow {
  run_id: string;
  epsilon: string | number;
  inversion_r2: number;
  inversion_baseline_r2: number;
  attribute_inference_acc: number;
  attribute_baseline_acc: number;
  membership_inference_auc: number;
  membership_baseline_auc: number;
  leakage_score: number;
}

function formatEps(eps: string | number): string {
  const s = String(eps);
  return s === "inf" || s === "Infinity" ? "No DP (∞)" : `ε = ${s}`;
}

export function PrivacyPage() {
  const qc = useQueryClient();
  const [selectedEps, setSelectedEps] = useState<string>("all");

  const q = useQuery({
    queryKey: ["privacy-results"],
    queryFn: () => apiFetch<{ results: LeakageRow[] | null }>("/privacy/results"),
    refetchInterval: 5000,
  });

  const attackMut = useMutation({
    mutationFn: () => apiFetch("/privacy/attack", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["privacy-results"] }),
  });

  const rows = q.data?.results || [];

  const epsOptions = useMemo(() => {
    const uniq = Array.from(new Set(rows.map((r) => String(r.epsilon))));
    return [
      { value: "all", label: "All ε" },
      ...uniq.map((e) => ({ value: e, label: e === "inf" ? "∞" : `ε ${e}` })),
    ];
  }, [rows]);

  const activeRow = useMemo(() => {
    if (rows.length === 0) return null;
    if (selectedEps === "all") return rows[rows.length - 1];
    return rows.find((r) => String(r.epsilon) === selectedEps) || rows[0];
  }, [rows, selectedEps]);

  const chartData = useMemo(
    () =>
      rows.map((r) => ({
        name: r.epsilon === "inf" ? "∞" : `ε=${r.epsilon}`,
        "Inversion R²": Number(r.inversion_r2.toFixed(4)),
        "Membership AUC": Number(r.membership_inference_auc.toFixed(4)),
        "Attr Inf Acc": Number(r.attribute_inference_acc.toFixed(4)),
      })),
    [rows]
  );

  const columns: ColumnDef<LeakageRow>[] = [
    {
      key: "run_id",
      header: "Run ID",
      render: (r) => <span className="font-mono font-semibold text-[var(--ink)]">{r.run_id}</span>,
    },
    {
      key: "epsilon",
      header: "Privacy Budget",
      render: (r) => (
        <StatusPill
          label={formatEps(r.epsilon)}
          tone={String(r.epsilon) === "inf" ? "pending" : "ok"}
        />
      ),
    },
    {
      key: "inv",
      header: "Inversion R² (base 0.0)",
      align: "right",
      render: (r) => <span className="font-mono tabular-nums">{r.inversion_r2.toFixed(4)}</span>,
    },
    {
      key: "attr",
      header: "Attr Inf Acc",
      align: "right",
      render: (r) => (
        <span className="font-mono tabular-nums">
          {r.attribute_inference_acc.toFixed(4)}{" "}
          <span className="text-[var(--ink-3)]">(base {r.attribute_baseline_acc.toFixed(2)})</span>
        </span>
      ),
    },
    {
      key: "mia",
      header: "Membership AUC (base 0.5)",
      align: "right",
      render: (r) => <span className="font-mono tabular-nums">{r.membership_inference_auc.toFixed(4)}</span>,
    },
    {
      key: "score",
      header: "Leakage Score",
      align: "right",
      render: (r) => (
        <span className="font-mono font-semibold tabular-nums text-[var(--ink)]">
          {r.leakage_score.toFixed(4)}
        </span>
      ),
    },
  ];

  if (q.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-12 gap-5">
          <Skeleton className="col-span-12 lg:col-span-6 h-52" />
          <Skeleton className="col-span-12 lg:col-span-6 h-52" />
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Privacy Lab</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Empirical leakage evaluation and differential-privacy guarantees across bank boundaries.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {rows.length > 0 && (
            <SegmentedControl options={epsOptions} value={selectedEps} onChange={setSelectedEps} />
          )}
          <Button variant="primary" loading={attackMut.isPending} onClick={() => attackMut.mutate()}>
            <ShieldAlert className="h-4 w-4" />
            Run leakage attacks
          </Button>
        </div>
      </div>

      {/* Boundary diagram + What leaves / What never leaves */}
      <div className="grid grid-cols-12 gap-5">
        <Card
          className="col-span-12 lg:col-span-6"
          title="What leaves a bank"
          subtitle="Strictly bounded, clipped, and DP-noised boundary signals"
          action={<StatusPill label="Protected" tone="ok" />}
        >
          <ul className="space-y-2.5 text-sm text-[var(--ink-2)]">
            <li className="flex items-start gap-2.5">
              <UploadCloud className="mt-0.5 h-4 w-4 shrink-0 text-[var(--teal)]" />
              <span>HMAC-SHA256 pseudonymous account tokens (16-byte truncated)</span>
            </li>
            <li className="flex items-start gap-2.5">
              <UploadCloud className="mt-0.5 h-4 w-4 shrink-0 text-[var(--teal)]" />
              <span>Model weight updates aggregated via FedAvg / FedProx</span>
            </li>
            <li className="flex items-start gap-2.5">
              <UploadCloud className="mt-0.5 h-4 w-4 shrink-0 text-[var(--teal)]" />
              <span>L2-clipped, Gaussian-noised boundary embeddings (d = 16, float16)</span>
            </li>
            <li className="flex items-start gap-2.5">
              <UploadCloud className="mt-0.5 h-4 w-4 shrink-0 text-[var(--teal)]" />
              <span>Account risk scores emitted only during live ring alerts</span>
            </li>
          </ul>
        </Card>

        <Card
          className="col-span-12 lg:col-span-6"
          title="What never leaves a bank"
          subtitle="Retained inside each bank's private enclave"
          action={<StatusPill label="Isolated" tone="danger" />}
        >
          <ul className="space-y-2.5 text-sm text-[var(--ink-2)]">
            <li className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[var(--crimson)]" />
              <span>Raw account identifiers (revealed only via audit-logged bank API)</span>
            </li>
            <li className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[var(--crimson)]" />
              <span>Raw transaction records, amounts, timestamps, or currencies</span>
            </li>
            <li className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[var(--crimson)]" />
              <span>Raw or standardized node feature vectors</span>
            </li>
            <li className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[var(--crimson)]" />
              <span>Intra-bank transaction graph topology</span>
            </li>
          </ul>
        </Card>
      </div>

      {/* DP Pipeline Diagram */}
      <Card title="Boundary Exchange Pipeline" subtitle="Zero raw data crosses the consortium boundary">
        <div className="grid grid-cols-1 items-center gap-3 md:grid-cols-5">
          <div className="rounded-xl border border-[var(--line)] bg-[var(--card-muted)] p-3.5 text-center">
            <div className="text-[12px] font-semibold text-[var(--ink-2)]">1. Bank Enclave</div>
            <div className="mt-1 text-sm font-bold text-[var(--ink)]">Local Graph + GNN</div>
          </div>
          <div className="text-center font-mono text-sm text-[var(--ink-3)]">→</div>
          <div className="rounded-xl border border-[var(--accent)]/30 bg-[var(--accent-soft)] p-3.5 text-center">
            <div className="text-[12px] font-semibold text-[var(--accent-ink)]">2. DP Mechanism</div>
            <div className="mt-1 text-sm font-bold text-[var(--ink)]">
              L2 Clip + Gaussian Noise ({activeRow ? formatEps(activeRow.epsilon) : "ε"})
            </div>
          </div>
          <div className="text-center font-mono text-sm text-[var(--ink-3)]">→</div>
          <div className="rounded-xl border border-[var(--teal)]/30 bg-[var(--teal-soft)] p-3.5 text-center">
            <div className="text-[12px] font-semibold text-[var(--teal-ink)]">3. Coordinator</div>
            <div className="mt-1 text-sm font-bold text-[var(--ink)]">Cross-Bank Scoring</div>
          </div>
        </div>
      </Card>

      {rows.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck className="h-6 w-6" />}
          message="No leakage attack results yet. Run empirical inversion, attribute, and membership attacks to populate this view."
          action={
            <Button variant="primary" loading={attackMut.isPending} onClick={() => attackMut.mutate()}>
              Run leakage attacks
            </Button>
          }
        />
      ) : (
        <>
          {activeRow && (
            <div className="grid grid-cols-12 gap-5">
              <StatTile
                className="col-span-12 md:col-span-4"
                label="Embedding Inversion R²"
                value={activeRow.inversion_r2.toFixed(4)}
                delta={`Baseline ${activeRow.inversion_baseline_r2.toFixed(2)}`}
                deltaTone={activeRow.inversion_r2 <= 0.1 ? "good" : "bad"}
                caption={`Selected: ${formatEps(activeRow.epsilon)} (lower is safer)`}
              />
              <StatTile
                className="col-span-12 md:col-span-4"
                label="Membership Inference AUC"
                value={activeRow.membership_inference_auc.toFixed(4)}
                delta={`Random guess ${activeRow.membership_baseline_auc.toFixed(2)}`}
                deltaTone={Math.abs(activeRow.membership_inference_auc - 0.5) < 0.08 ? "good" : "bad"}
                caption="Near 0.50 indicates indistinguishable membership"
              />
              <StatTile
                className="col-span-12 md:col-span-4"
                label="Attribute Inference Acc"
                value={activeRow.attribute_inference_acc.toFixed(4)}
                delta={`Baseline ${activeRow.attribute_baseline_acc.toFixed(4)}`}
                deltaTone={
                  activeRow.attribute_inference_acc <= activeRow.attribute_baseline_acc + 0.05 ? "good" : "bad"
                }
                caption={`Composite leakage score: ${activeRow.leakage_score.toFixed(4)}`}
              />
            </div>
          )}

          <div className="grid grid-cols-12 gap-5">
            <Card
              className="col-span-12 lg:col-span-5"
              title="Attack Metrics by Privacy Budget"
              subtitle="Membership AUC vs 0.5 random-guess line"
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
                    {renderHatchedDefs()}
                    <CartesianGrid {...CHART_GRID_PROPS} />
                    <XAxis dataKey="name" {...CHART_AXIS_PROPS} />
                    <YAxis domain={[0, 1]} {...CHART_AXIS_PROPS} />
                    <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                    <ReferenceLine y={0.5} stroke="var(--teal)" strokeDasharray="4 4" />
                    <Bar
                      dataKey="Membership AUC"
                      fill="var(--ink)"
                      radius={[6, 6, 0, 0]}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="Inversion R²"
                      fill="url(#rr-hatch-crimson)"
                      radius={[6, 6, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card
              className="col-span-12 lg:col-span-7"
              title="Empirical Attack Results"
              subtitle={`${rows.length} privacy configurations evaluated`}
            >
              <DataTable
                data={rows}
                columns={columns}
                rowKey={(r) => r.run_id}
                searchable
                searchPlaceholder="Filter runs or ε..."
                searchFilter={(r, q) =>
                  r.run_id.toLowerCase().includes(q) || String(r.epsilon).toLowerCase().includes(q)
                }
              />
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
