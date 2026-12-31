import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { apiFetch } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

interface AuditEntry {
  id: number;
  timestamp_utc: string;
  actor: string;
  action: string;
  target: string;
  details: Record<string, unknown>;
  entry_hash: string;
}

export function AuditPage() {
  const [verifyRes, setVerifyRes] = useState<{ valid: boolean; entries: number } | null>(null);
  const q = useQuery({
    queryKey: ["audit"],
    queryFn: () => apiFetch<AuditEntry[]>("/audit?limit=100"),
  });

  async function handleVerify() {
    const res = await apiFetch<{ valid: boolean; entries: number }>("/audit/verify");
    setVerifyRes(res);
  }

  if (q.isLoading) return <LoadingState message="Loading audit log..." />;
  if (q.error) return <ErrorState error={q.error} />;

  const entries = q.data || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Append-Only Audit Log</h1>
          <p className="text-sm text-slate-400">
            SHA-256 hash-chained log of account reveals, freeze recommendations, and bank actions.
          </p>
        </div>
        <button
          onClick={handleVerify}
          className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500"
        >
          Verify chain integrity
        </button>
      </div>

      {verifyRes && (
        <div
          className={`rounded-lg border p-3 text-xs font-medium ${
            verifyRes.valid
              ? "border-emerald-700 bg-emerald-950/40 text-emerald-300"
              : "border-rose-700 bg-rose-950/40 text-rose-300"
          }`}
        >
          {verifyRes.valid
            ? `Chain integrity VERIFIED across ${verifyRes.entries} entries.`
            : `Chain integrity FAILED!`}
        </div>
      )}

      {entries.length === 0 ? (
        <EmptyState title="No audit entries recorded yet." />
      ) : (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">ID</th>
                <th className="py-2">Timestamp</th>
                <th className="py-2">Actor</th>
                <th className="py-2">Action</th>
                <th className="py-2">Target</th>
                <th className="py-2">Hash</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id} className="border-b border-slate-800/50">
                  <td className="py-2">{e.id}</td>
                  <td className="py-2 font-mono text-slate-400">{e.timestamp_utc}</td>
                  <td className="py-2">{e.actor}</td>
                  <td className="py-2 font-mono text-emerald-300">{e.action}</td>
                  <td className="py-2 font-mono">{e.target}</td>
                  <td className="py-2 font-mono text-slate-500">{e.entry_hash.slice(0, 16)}...</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
