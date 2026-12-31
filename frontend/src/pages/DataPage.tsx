import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { apiFetch } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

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

  if (q.isLoading) return <LoadingState message="Loading dataset manifest..." />;
  if (q.error) return <ErrorState error={q.error} />;

  const manifest = q.data?.manifest;
  const banks = q.data?.partition?.banks ? Object.values(q.data.partition.banks) : [];
  const preview = q.data?.preview_rows || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Data & Bank Partitions</h1>
          <p className="text-sm text-amber-300/90">
            Each bank&apos;s graph is private. This page shows only aggregate statistics.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-300">
            Banks:
            <select
              value={numBanks}
              onChange={(e) => setNumBanks(Number(e.target.value))}
              className="ml-2 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs"
            >
              {[3, 4, 5, 6].map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-300">
            Train Split:
            <select
              value={trainRatio}
              onChange={(e) => setTrainRatio(Number(e.target.value))}
              className="ml-2 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs"
            >
              <option value={0.6}>60 / 20 / 20</option>
              <option value={0.7}>70 / 15 / 15</option>
            </select>
          </label>
          <button
            onClick={() => prepMut.mutate()}
            disabled={prepMut.isPending}
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {prepMut.isPending ? "Partitioning..." : "Partition into banks"}
          </button>
        </div>
      </div>

      {!manifest ? (
        <EmptyState title="No dataset manifest found in data/raw/MANIFEST.json." />
      ) : (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-white">Verified Manifest ({q.data?.dataset})</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2">File</th>
                  <th className="py-2">Lines</th>
                  <th className="py-2">Size (MB)</th>
                  <th className="py-2">SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(manifest.files).map(([fname, info]) => (
                  <tr key={fname} className="border-b border-slate-800/50">
                    <td className="py-2 font-mono text-slate-200">{fname}</td>
                    <td className="py-2">{info.line_count.toLocaleString()}</td>
                    <td className="py-2">{(info.size_bytes / (1024 * 1024)).toFixed(2)}</td>
                    <td className="py-2 font-mono text-slate-400">{info.sha256.slice(0, 24)}...</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {banks.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
          {banks.map((b) => (
            <div key={b.bank_id} className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-sm font-semibold text-emerald-300">{b.bank_id}</div>
              <div className="mt-2 space-y-1 text-xs text-slate-300">
                <div>Nodes: {b.num_nodes.toLocaleString()}</div>
                <div>Intra edges: {b.intra_edges_total.toLocaleString()}</div>
                <div>Cross-bank edges: {b.cross_bank_edges_total.toLocaleString()}</div>
                <div>Boundary accounts: {b.boundary_accounts.toLocaleString()}</div>
                <div>Train positive rate: {(b.train_positive_rate * 100).toFixed(3)}%</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {preview.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-white">Real CSV Schema Preview (First 20 Rows)</h2>
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  {Object.keys(preview[0]).map((col) => (
                    <th key={col} className="px-2 py-1.5 whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.map((row, idx) => (
                  <tr key={idx} className="border-b border-slate-800/40">
                    {Object.values(row).map((val, cidx) => (
                      <td key={cidx} className="px-2 py-1 whitespace-nowrap font-mono text-slate-300">
                        {String(val)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
