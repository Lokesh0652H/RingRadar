import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch, TrainingRun } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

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
  partition: { num_banks: number } | null;
}

export function OverviewPage() {
  const qc = useQueryClient();
  const [pipelineLogs, setPipelineLogs] = useState<string[]>([]);
  const [running, setRunning] = useState(false);

  const dataQ = useQuery({ queryKey: ["datasets"], queryFn: () => apiFetch<DatasetsResponse>("/datasets") });
  const runsQ = useQuery({ queryKey: ["training-runs"], queryFn: () => apiFetch<TrainingRun[]>("/training/runs") });
  const benchQ = useQuery({
    queryKey: ["benchmark-results"],
    queryFn: () => apiFetch<{ summary: unknown }>("/benchmark/results"),
  });
  const streamQ = useQuery({
    queryKey: ["stream-state"],
    queryFn: () => apiFetch<{ status: string; events_processed: number }>("/stream/state"),
  });

  const cancelMut = useMutation({
    mutationFn: () => {
      setRunning(false);
      return Promise.resolve();
    },
  });

  async function runFullPipeline() {
    setRunning(true);
    setPipelineLogs(["Starting full pipeline..."]);
    try {
      setPipelineLogs((p) => [...p, "1. Triggering /data/prepare..."]);
      await apiFetch("/data/prepare", { method: "POST", body: JSON.stringify({ num_banks: 4 }) });
      setPipelineLogs((p) => [...p, "2. Triggering /benchmark/run..."]);
      await apiFetch("/benchmark/run", { method: "POST" });
      setPipelineLogs((p) => [...p, "3. Triggering /privacy/attack..."]);
      await apiFetch("/privacy/attack", { method: "POST" });
      await qc.invalidateQueries();
      setPipelineLogs((p) => [...p, "Pipeline jobs queued and refreshed."]);
    } catch (e) {
      setPipelineLogs((p) => [...p, `Error: ${e instanceof Error ? e.message : String(e)}`]);
    } finally {
      setRunning(false);
    }
  }

  if (dataQ.isLoading || runsQ.isLoading) return <LoadingState message="Loading overview..." />;
  if (dataQ.error) return <ErrorState error={dataQ.error} />;
  if (runsQ.error) return <ErrorState error={runsQ.error} />;

  const profile = dataQ.data?.profile;
  const runs = runsQ.data || [];
  const localRuns = runs.filter((r) => r.mode === "local");
  const fedRuns = runs.filter((r) => r.mode === "federated");
  const bestLocalAuc = localRuns.length
    ? Math.max(...localRuns.map((r) => r.metrics?.pooled_test_metrics?.auc_roc ?? 0))
    : null;
  const bestFedAuc = fedRuns.length
    ? Math.max(...fedRuns.map((r) => r.metrics?.pooled_test_metrics?.auc_roc ?? 0))
    : null;

  const steps = [
    { label: "Data downloaded", done: Boolean(dataQ.data?.manifest), to: "/data", req: "Download dataset" },
    { label: "Partitioned", done: Boolean(dataQ.data?.partition), to: "/data", req: "Requires data" },
    { label: "Trained (local)", done: localRuns.length > 0, to: "/training", req: "Requires partition" },
    { label: "Trained (federated)", done: fedRuns.length > 0, to: "/training", req: "Requires partition" },
    { label: "Benchmarked", done: Boolean(benchQ.data?.summary), to: "/benchmark", req: "Requires runs" },
    {
      label: "Streaming",
      done: (streamQ.data?.events_processed ?? 0) > 0,
      to: "/radar",
      req: "Requires trained model",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">RingRadar Operations Overview</h1>
          <p className="text-sm text-slate-400">
            Cross-bank mule-ring detection via federated GNNs and DP boundary embedding exchange.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={runFullPipeline}
            disabled={running}
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {running ? "Running..." : "Run full pipeline"}
          </button>
          {running && (
            <button
              onClick={() => cancelMut.mutate()}
              className="rounded-md border border-rose-700 px-3 py-2 text-sm text-rose-300 hover:bg-rose-950/50"
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {!profile ? (
        <EmptyState
          title="Dataset not profiled yet. Go to Data & Banks to download and profile."
          action={
            <Link to="/data" className="rounded bg-slate-800 px-3 py-1.5 text-xs text-white">
              Go to Data & Banks
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Dataset</div>
            <div className="mt-1 text-lg font-semibold text-white">{dataQ.data?.dataset}</div>
            <div className="text-xs text-slate-500">{dataQ.data?.partition?.num_banks ?? "-"} banks</div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Accounts / Transactions</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {profile.unique_accounts.toLocaleString()}
            </div>
            <div className="text-xs text-slate-500">{profile.row_count.toLocaleString()} tx</div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Cross-Bank / Illicit Rate</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {(profile.cross_bank_share * 100).toFixed(2)}%
            </div>
            <div className="text-xs text-slate-500">Illicit: {(profile.illicit_ratio * 100).toFixed(4)}%</div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Best AUC (Local vs Federated)</div>
            {bestLocalAuc !== null && bestFedAuc !== null ? (
              <div className="mt-1 text-lg font-semibold text-emerald-400">
                {bestLocalAuc.toFixed(4)} → {bestFedAuc.toFixed(4)}
              </div>
            ) : (
              <div className="mt-1 text-sm text-slate-400">No training run yet</div>
            )}
          </div>
        </div>
      )}

      <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-200">Pipeline Status</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          {steps.map((s) => (
            <Link
              key={s.label}
              to={s.to}
              className={`rounded-md border p-3 text-left transition ${
                s.done
                  ? "border-emerald-800/70 bg-emerald-950/30 hover:bg-emerald-950/50"
                  : "border-slate-800 bg-slate-950/50 hover:bg-slate-800/50"
              }`}
            >
              <div className="text-xs font-medium text-white">{s.label}</div>
              <div className={`mt-1 text-[11px] ${s.done ? "text-emerald-400" : "text-slate-500"}`}>
                {s.done ? "Complete" : s.req}
              </div>
            </Link>
          ))}
        </div>
      </div>

      {pipelineLogs.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-300">
          {pipelineLogs.map((line, i) => (
            <div key={i}>{line}</div>
          ))}
        </div>
      )}
    </div>
  );
}
