import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, Layers } from "lucide-react";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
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
import { BankChip, CopyableToken, ProgressBar, getBankColorVar } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, Select, Skeleton } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

interface BankMeta {
  bank_id: string;
  num_nodes: number;
  intra_edges_total: number;
  cross_bank_edges_total: number;
  boundary_accounts: number;
  train_positive_rate: number;
}

interface DatasetsData {
  dataset: string;
  manifest: { files: Record<string, { size_bytes: number; sha256: string; line_count: number }> } | null;
  partition: { banks: Record<string, BankMeta>; num_banks: number } | null;
  preview_rows: Array<Record<string, unknown>>;
}

interface ManifestRow {
  filename: string;
  line_count: number;
  size_mb: string;
  sha256: string;
}

export function DataPage() {
  const qc = useQueryClient();
  const [numBanks, setNumBanks] = useState(4);
  const [trainRatio, setTrainRatio] = useState(0.6);

  const q = useQuery({ queryKey: ["datasets"], queryFn: () => apiFetch<DatasetsData>("/datasets") });

  const prepMut = useMutation({
    mutationFn: () =>
      apiFetch("/data/prepare", {
        method: "POST",
        body: JSON.stringify({
          dataset: q.data?.dataset || "HI-Small",
          num_banks: numBanks,
          train_ratio: trainRatio,
          val_ratio: (1 - trainRatio) / 2,
          test_ratio: (1 - trainRatio) / 2,
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["datasets"] }),
  });

  if (q.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-12 gap-5">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="col-span-12 md:col-span-6 lg:col-span-3 h-44" />
          ))}
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  const manifest = q.data?.manifest;
  const banks = q.data?.partition?.banks ? Object.values(q.data.partition.banks) : [];
  const preview = q.data?.preview_rows || [];

  const manifestRows: ManifestRow[] = manifest
    ? Object.entries(manifest.files).map(([filename, info]) => ({
        filename,
        line_count: info.line_count,
        size_mb: (info.size_bytes / (1024 * 1024)).toFixed(2),
        sha256: info.sha256,
      }))
    : [];

  const manifestCols: ColumnDef<ManifestRow>[] = [
    {
      key: "filename",
      header: "File",
      render: (r) => <span className="font-mono font-semibold text-[var(--ink)]">{r.filename}</span>,
    },
    {
      key: "lines",
      header: "Lines",
      align: "right",
      render: (r) => <span className="font-mono tabular-nums">{r.line_count.toLocaleString()}</span>,
    },
    {
      key: "size",
      header: "Size (MB)",
      align: "right",
      render: (r) => <span className="font-mono tabular-nums">{r.size_mb}</span>,
    },
    {
      key: "sha256",
      header: "SHA-256",
      render: (r) => <CopyableToken token={r.sha256} />,
    },
  ];

  const flowChartData = banks.map((b) => ({
    bank: b.bank_id,
    "Intra-bank": b.intra_edges_total,
    "Cross-bank": b.cross_bank_edges_total,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Data & Banks</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Each bank&apos;s graph is private. Only aggregate shard counts and boundary ratios appear here.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="w-28">
            <Select
              label="Banks"
              value={String(numBanks)}
              onChange={(v) => setNumBanks(Number(v))}
              options={[3, 4, 5, 6].map((k) => ({ value: String(k), label: `${k} banks` }))}
            />
          </div>
          <div className="w-36">
            <Select
              label="Train Split"
              value={String(trainRatio)}
              onChange={(v) => setTrainRatio(Number(v))}
              options={[
                { value: "0.6", label: "60 / 20 / 20" },
                { value: "0.7", label: "70 / 15 / 15" },
              ]}
            />
          </div>
          <div className="pt-5">
            <Button variant="primary" loading={prepMut.isPending} onClick={() => prepMut.mutate()}>
              <Layers className="h-4 w-4" />
              Partition into banks
            </Button>
          </div>
        </div>
      </div>

      {banks.length > 0 && (
        <div className="grid grid-cols-12 gap-5">
          {banks.map((b) => {
            const boundaryShare = b.num_nodes > 0 ? (b.boundary_accounts / b.num_nodes) * 100 : 0;
            return (
              <div
                key={b.bank_id}
                className="bento-card col-span-12 md:col-span-6 lg:col-span-3 p-5"
                style={{ borderTop: `3px solid ${getBankColorVar(b.bank_id)}` }}
              >
                <div className="flex items-center justify-between">
                  <BankChip bankId={b.bank_id} />
                  <span className="font-mono text-xs text-[var(--ink-3)]">
                    {(b.train_positive_rate * 100).toFixed(2)}% pos
                  </span>
                </div>
                <div className="mt-4 text-3xl font-bold tabular-nums text-[var(--ink)]">
                  {b.num_nodes.toLocaleString()}
                </div>
                <div className="text-xs text-[var(--ink-2)]">Local accounts</div>
                <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-xl bg-[var(--card-muted)] p-2.5">
                    <div className="text-[var(--ink-3)]">Intra edges</div>
                    <div className="mt-0.5 font-mono font-semibold tabular-nums text-[var(--ink)]">
                      {b.intra_edges_total.toLocaleString()}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[var(--card-muted)] p-2.5">
                    <div className="text-[var(--ink-3)]">Cross-bank</div>
                    <div className="mt-0.5 font-mono font-semibold tabular-nums text-[var(--ink)]">
                      {b.cross_bank_edges_total.toLocaleString()}
                    </div>
                  </div>
                </div>
                <div className="mt-4">
                  <div className="mb-1 flex items-center justify-between text-xs text-[var(--ink-2)]">
                    <span>Boundary accounts</span>
                    <span className="font-mono tabular-nums">
                      {b.boundary_accounts.toLocaleString()} ({boundaryShare.toFixed(1)}%)
                    </span>
                  </div>
                  <ProgressBar value={boundaryShare} max={100} />
                </div>
              </div>
            );
          })}
        </div>
      )}

      {!manifest ? (
        <EmptyState
          icon={<Database className="h-6 w-6" />}
          message="No dataset manifest found in data/raw/MANIFEST.json."
          action={
            <Button variant="primary" loading={prepMut.isPending} onClick={() => prepMut.mutate()}>
              Partition into banks
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-12 gap-5">
          <Card
            className="col-span-12 lg:col-span-5"
            title="Inter-Bank vs Intra-Bank Edges"
            subtitle="Cross-bank edges require federated BEE to trace"
          >
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={flowChartData} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
                  {renderHatchedDefs()}
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="bank" {...CHART_AXIS_PROPS} />
                  <YAxis
                    {...CHART_AXIS_PROPS}
                    tickFormatter={(v: number) =>
                      v >= 1_000_000 ? `${(v / 1_000_000).toFixed(1)}M` : v >= 1_000 ? `${Math.round(v / 1_000)}k` : String(v)
                    }
                  />
                  <Tooltip wrapperStyle={CHART_TOOLTIP_WRAPPER} content={<ChartTooltipCard />} />
                  <Bar
                    dataKey="Intra-bank"
                    fill="var(--ink)"
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="Cross-bank"
                    fill="url(#rr-hatch-orange)"
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card
            className="col-span-12 lg:col-span-7"
            title={`Verified Manifest (${q.data?.dataset})`}
            subtitle="SHA-256 verified source files"
          >
            <DataTable data={manifestRows} columns={manifestCols} rowKey={(r) => r.filename} />
          </Card>
        </div>
      )}

      {preview.length > 0 && (
        <Card
          title="Real CSV Schema Preview"
          subtitle="First 20 rows from the verified transaction log"
        >
          <div tabIndex={0} className="max-h-72 overflow-auto rounded-2xl border border-[var(--line)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-[var(--card-muted)] text-[var(--ink-2)]">
                <tr>
                  {Object.keys(preview[0]).map((col) => (
                    <th key={col} className="px-3 py-2.5 font-semibold whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.map((row, idx) => (
                  <tr
                    key={idx}
                    className="border-t border-[var(--line)] hover:bg-[var(--card-muted)]/60"
                  >
                    {Object.values(row).map((val, cidx) => (
                      <td
                        key={cidx}
                        className="px-3 py-2 font-mono whitespace-nowrap text-[var(--ink)]"
                      >
                        {String(val)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
