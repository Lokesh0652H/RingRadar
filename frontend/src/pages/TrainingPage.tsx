import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch, TrainingRun } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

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

  if (runsQ.isLoading) return <LoadingState message="Loading training runs..." />;
  if (runsQ.error) return <ErrorState error={runsQ.error} />;

  const runs = runsQ.data || [];
  const activeDetailId = selectedIds[0] || runs.find((r) => (r.metrics?.rounds?.length ?? 0) > 0)?.run_id;
  const activeDetail = runs.find((r) => r.run_id === activeDetailId);
  const roundRows = activeDetail?.metrics?.rounds || activeDetail?.rounds || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Training Lab</h1>
        <p className="text-sm text-slate-400">
          Launch FedAvg / RingRadar BEE+DP training runs across bank services and inspect round curves.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 rounded-lg border border-slate-800 bg-slate-900/60 p-4 md:grid-cols-5">
        <label className="text-xs text-slate-300" title="Training mode: fedavg or federated (BEE+DP)">
          Mode
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          >
            <option value="federated">Federated (BEE+DP)</option>
            <option value="fedavg">FedAvg (No BEE)</option>
          </select>
        </label>
        <label className="text-xs text-slate-300" title="2-layer GNN backbone">
          Model
          <select
            value={modelType}
            onChange={(e) => setModelType(e.target.value)}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          >
            <option value="graphsage">GraphSAGE</option>
            <option value="gat">GAT</option>
          </select>
        </label>
        <label className="text-xs text-slate-300" title="Federated communication rounds">
          Rounds
          <input
            type="number"
            value={rounds}
            onChange={(e) => setRounds(Number(e.target.value))}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          />
        </label>
        <label className="text-xs text-slate-300" title="Local epochs per round">
          Local Epochs
          <input
            type="number"
            value={localEpochs}
            onChange={(e) => setLocalEpochs(Number(e.target.value))}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          />
        </label>
        <label className="text-xs text-slate-300" title="Hidden & boundary embedding dims">
          Hidden / Embed d
          <div className="mt-1 flex gap-1">
            <input
              type="number"
              value={hiddenDim}
              onChange={(e) => setHiddenDim(Number(e.target.value))}
              className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
            />
            <input
              type="number"
              value={embedDim}
              onChange={(e) => setEmbedDim(Number(e.target.value))}
              className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
            />
          </div>
        </label>
        <label className="text-xs text-slate-300" title="Learning rate">
          LR
          <input
            type="number"
            step="0.001"
            value={lr}
            onChange={(e) => setLr(Number(e.target.value))}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          />
        </label>
        <label className="text-xs text-slate-300" title="Privacy budget epsilon">
          Privacy ε ({epsilon})
          <input
            type="range"
            min="1"
            max="8"
            step="1"
            value={epsilon}
            onChange={(e) => setEpsilon(Number(e.target.value))}
            className="mt-2 w-full"
          />
        </label>
        <label className="text-xs text-slate-300" title="Deterministic random seed">
          Seed
          <input
            type="number"
            value={seed}
            onChange={(e) => setSeed(Number(e.target.value))}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5"
          />
        </label>
        <div className="col-span-2 flex items-end">
          <button
            onClick={() => startMut.mutate()}
            disabled={startMut.isPending}
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {startMut.isPending ? "Starting..." : "Start training"}
          </button>
        </div>
      </div>

      {roundRows.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="h-64 rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="mb-2 text-xs font-semibold text-slate-300">
              Train Loss ({activeDetail?.run_id})
            </div>
            <ResponsiveContainer width="100%" height="90%">
              <LineChart data={roundRows}>
                <CartesianGrid stroke="#1e293b" />
                <XAxis dataKey="round_num" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip />
                <Line type="monotone" dataKey="avg_train_loss" stroke="#f59e0b" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="h-64 rounded-lg border border-slate-800 bg-slate-900/60 p-4">
            <div className="mb-2 text-xs font-semibold text-slate-300">
              Validation PR-AUC & ε Spent ({activeDetail?.run_id})
            </div>
            <ResponsiveContainer width="100%" height="90%">
              <LineChart data={roundRows}>
                <CartesianGrid stroke="#1e293b" />
                <XAxis dataKey="round_num" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip />
                <Line type="monotone" dataKey="val_pr_auc" stroke="#10b981" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {runs.length === 0 ? (
        <EmptyState title="No training run yet. Start a run above." />
      ) : (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-white">Stored Training Runs ({runs.length})</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2">Select</th>
                  <th className="py-2">Run ID</th>
                  <th className="py-2">Mode</th>
                  <th className="py-2">Status</th>
                  <th className="py-2">AUC-ROC</th>
                  <th className="py-2">PR-AUC</th>
                  <th className="py-2">P@10%R</th>
                  <th className="py-2">F1</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const m = r.metrics?.pooled_test_metrics;
                  const checked = selectedIds.includes(r.run_id);
                  return (
                    <tr key={r.run_id} className="border-b border-slate-800/50">
                      <td className="py-2">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setSelectedIds((prev) =>
                              checked ? prev.filter((x) => x !== r.run_id) : [r.run_id, ...prev].slice(0, 2)
                            )
                          }
                        />
                      </td>
                      <td className="py-2 font-mono text-emerald-300">{r.run_id}</td>
                      <td className="py-2">{r.mode}</td>
                      <td className="py-2">{r.status}</td>
                      <td className="py-2">{m ? m.auc_roc.toFixed(4) : "-"}</td>
                      <td className="py-2">{m ? m.pr_auc.toFixed(4) : "-"}</td>
                      <td className="py-2">{m ? m.p_at_r10.toFixed(4) : "-"}</td>
                      <td className="py-2">{m ? m.f1.toFixed(4) : "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
