import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

interface BenchmarkGroup {
  group: string;
  label: string;
  epsilon: string;
  leakage_score: number | null;
  metrics: Record<string, { mean: number; std: number }>;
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

  if (q.isLoading) return <LoadingState message="Loading benchmark results..." />;
  if (q.error) return <ErrorState error={q.error} />;

  const summary = q.data?.summary;
  const groups = summary?.groups || [];
  const barData = groups.map((g) => ({
    name: g.group,
    pr_auc: g.metrics.pr_auc.mean,
    auc_roc: g.metrics.auc_roc.mean,
  }));
  const epsCurve = groups
    .filter((g) => g.group.startsWith("bee_"))
    .map((g) => ({ eps: g.epsilon, auc_roc: g.metrics.auc_roc.mean, pr_auc: g.metrics.pr_auc.mean }))
    .reverse();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Benchmark & Ablations</h1>
          <p className="text-sm text-amber-300/90">
            Dataset is synthetic; results may not transfer to real UPI traffic. (Altman et al. 2023)
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => runMut.mutate()}
            disabled={runMut.isPending}
            className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500"
          >
            {runMut.isPending ? "Running..." : "Run benchmark"}
          </button>
          <a
            href="/api/export/report/benchmark"
            target="_blank"
            rel="noreferrer"
            className="rounded-md border border-slate-700 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
          >
            Export report (PDF)
          </a>
        </div>
      </div>

      {!summary ? (
        <EmptyState title="No benchmark summary yet. Click Run benchmark." />
      ) : (
        <>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2">Method</th>
                  <th className="py-2">ε</th>
                  <th className="py-2">AUC-ROC</th>
                  <th className="py-2">PR-AUC</th>
                  <th className="py-2">P@10% Recall</th>
                  <th className="py-2">F1</th>
                  <th className="py-2">Leakage</th>
                </tr>
              </thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.group} className="border-b border-slate-800/50">
                    <td className="py-2 font-medium text-white">{g.label}</td>
                    <td className="py-2 font-mono">{g.epsilon}</td>
                    <td className="py-2 font-mono">
                      {g.metrics.auc_roc.mean.toFixed(4)} ± {g.metrics.auc_roc.std.toFixed(4)}
                    </td>
                    <td className="py-2 font-mono text-emerald-300">
                      {g.metrics.pr_auc.mean.toFixed(4)} ± {g.metrics.pr_auc.std.toFixed(4)}
                    </td>
                    <td className="py-2 font-mono">
                      {g.metrics.p_at_r10.mean.toFixed(4)} ± {g.metrics.p_at_r10.std.toFixed(4)}
                    </td>
                    <td className="py-2 font-mono">
                      {g.metrics.f1.mean.toFixed(4)} ± {g.metrics.f1.std.toFixed(4)}
                    </td>
                    <td className="py-2 font-mono">
                      {g.leakage_score === null ? "-" : g.leakage_score.toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="h-64 rounded-lg border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-2 text-xs font-semibold text-slate-300">PR-AUC by Method</div>
              <ResponsiveContainer width="100%" height="90%">
                <BarChart data={barData}>
                  <CartesianGrid stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={10} />
                  <Tooltip />
                  <Bar dataKey="pr_auc" fill="#10b981" />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="h-64 rounded-lg border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-2 text-xs font-semibold text-slate-300">Privacy–Utility Curve (PR-AUC vs ε)</div>
              <ResponsiveContainer width="100%" height="90%">
                <LineChart data={epsCurve}>
                  <CartesianGrid stroke="#1e293b" />
                  <XAxis dataKey="eps" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={10} />
                  <Tooltip />
                  <Line type="monotone" dataKey="pr_auc" stroke="#38bdf8" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
