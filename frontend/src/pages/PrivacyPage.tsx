import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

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

export function PrivacyPage() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["privacy-results"],
    queryFn: () => apiFetch<{ results: LeakageRow[] | null }>("/privacy/results"),
    refetchInterval: 5000,
  });

  const attackMut = useMutation({
    mutationFn: () => apiFetch("/privacy/attack", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["privacy-results"] }),
  });

  if (q.isLoading) return <LoadingState message="Loading privacy leakage results..." />;
  if (q.error) return <ErrorState error={q.error} />;

  const rows = q.data?.results || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Privacy Lab & Leakage Attacks</h1>
          <p className="text-sm text-slate-400">
            Empirical measurement of embedding inversion, attribute inference, and membership inference.
          </p>
        </div>
        <button
          onClick={() => attackMut.mutate()}
          disabled={attackMut.isPending}
          className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500"
        >
          {attackMut.isPending ? "Running..." : "Run leakage attacks"}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-emerald-900/60 bg-emerald-950/20 p-4 text-xs">
          <div className="font-semibold text-emerald-300">What Leaves a Bank</div>
          <ul className="mt-2 list-disc pl-4 space-y-1 text-slate-300">
            <li>HMAC-SHA256 pseudonymous tokens (16-byte truncated)</li>
            <li>Model weight updates (FedAvg/FedProx)</li>
            <li>Compressed, L2-clipped, Gaussian-noised boundary embeddings (d=16, float16)</li>
            <li>Account risk scores during live alerts</li>
          </ul>
        </div>
        <div className="rounded-lg border border-rose-900/60 bg-rose-950/20 p-4 text-xs">
          <div className="font-semibold text-rose-300">What Never Leaves a Bank</div>
          <ul className="mt-2 list-disc pl-4 space-y-1 text-slate-300">
            <li>Raw account IDs (revealed only via audit-logged bank endpoint)</li>
            <li>Raw transaction records, amounts, timestamps, or currencies</li>
            <li>Raw or standardized node feature vectors</li>
            <li>Intra-bank graph topology</li>
          </ul>
        </div>
      </div>

      {rows.length === 0 ? (
        <EmptyState title="No leakage attack results yet. Click Run leakage attacks." />
      ) : (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Run</th>
                <th className="py-2">ε</th>
                <th className="py-2">Inversion R² (base 0.0)</th>
                <th className="py-2">Attr Inf Acc</th>
                <th className="py-2">Attr Baseline</th>
                <th className="py-2">Membership AUC (base 0.5)</th>
                <th className="py-2">Leakage Score</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.run_id} className="border-b border-slate-800/50">
                  <td className="py-2 font-mono text-emerald-300">{r.run_id}</td>
                  <td className="py-2 font-mono">{String(r.epsilon)}</td>
                  <td className="py-2 font-mono">{r.inversion_r2.toFixed(4)}</td>
                  <td className="py-2 font-mono">{r.attribute_inference_acc.toFixed(4)}</td>
                  <td className="py-2 font-mono text-slate-400">{r.attribute_baseline_acc.toFixed(4)}</td>
                  <td className="py-2 font-mono">{r.membership_inference_auc.toFixed(4)}</td>
                  <td className="py-2 font-mono font-semibold text-white">{r.leakage_score.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
