import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { apiFetch } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/StateBox";

interface Advisory {
  advisory_id: string;
  ring_id: string;
  bank_id: string;
  accounts: string[];
  confidence: number;
  amount_at_risk: number;
  status: string;
  note: string;
}

export function BankConsolePage() {
  const { id = "bank_0" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const partQ = useQuery({
    queryKey: ["partition-summary"],
    queryFn: () => apiFetch<{ banks: Record<string, { num_nodes: number; intra_edges_total: number; cross_bank_edges_total: number }> }>("/partition/summary"),
  });

  const advQ = useQuery({
    queryKey: ["advisories", id],
    queryFn: () => apiFetch<Advisory[]>(`/advisories?bank_id=${id}`),
  });

  const patchMut = useMutation({
    mutationFn: ({ advId, status }: { advId: string; status: string }) =>
      apiFetch(`/advisories/${advId}`, {
        method: "PATCH",
        body: JSON.stringify({ bank_id: id, status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["advisories"] }),
  });

  if (advQ.isLoading) return <LoadingState message="Loading bank console..." />;
  if (advQ.error) return <ErrorState error={advQ.error} />;

  const banks = partQ.data?.banks ? Object.keys(partQ.data.banks) : ["bank_0", "bank_1", "bank_2", "bank_3"];
  const bankMeta = partQ.data?.banks?.[id];
  const advisories = advQ.data || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Bank Console: {id}</h1>
          <p className="text-sm text-amber-300/90">
            Remote counterparties appear strictly as pseudonymous HMAC tokens. Freezing is a bank-side decision.
          </p>
        </div>
        <select
          value={id}
          onChange={(e) => navigate(`/banks/${e.target.value}`)}
          className="rounded border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
        >
          {banks.map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>
      </div>

      {bankMeta && (
        <div className="grid grid-cols-3 gap-4">
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs">
            <div className="text-slate-400">Local Accounts</div>
            <div className="mt-1 text-lg font-semibold text-white">{bankMeta.num_nodes.toLocaleString()}</div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs">
            <div className="text-slate-400">Intra-Bank Edges</div>
            <div className="mt-1 text-lg font-semibold text-white">{bankMeta.intra_edges_total.toLocaleString()}</div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs">
            <div className="text-slate-400">Cross-Bank Boundary Edges</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {bankMeta.cross_bank_edges_total.toLocaleString()}
            </div>
          </div>
        </div>
      )}

      <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="mb-3 text-sm font-semibold text-white">Incoming Freeze Advisories ({advisories.length})</h2>
        {advisories.length === 0 ? (
          <EmptyState title="No freeze advisories for this bank yet." />
        ) : (
          <div className="space-y-3">
            {advisories.map((a) => (
              <div
                key={a.advisory_id}
                className="flex flex-wrap items-center justify-between gap-4 rounded border border-slate-800 bg-slate-950/70 p-3 text-xs"
              >
                <div>
                  <div className="font-mono text-emerald-300">
                    {a.advisory_id} • Ring {a.ring_id}
                  </div>
                  <div className="mt-1 text-slate-300">
                    Accounts: {a.accounts.join(", ")} • Status: <span className="font-semibold">{a.status}</span>
                  </div>
                  <div className="mt-0.5 text-slate-500">{a.note}</div>
                </div>
                <div className="flex gap-2">
                  {a.status === "PENDING" && (
                    <button
                      onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "ACKNOWLEDGED" })}
                      className="rounded bg-sky-600 px-2.5 py-1 text-white hover:bg-sky-500"
                    >
                      Acknowledge
                    </button>
                  )}
                  {a.status === "ACKNOWLEDGED" && (
                    <button
                      onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "FROZEN" })}
                      className="rounded bg-rose-600 px-2.5 py-1 text-white hover:bg-rose-500"
                    >
                      Freeze
                    </button>
                  )}
                  {(a.status === "PENDING" || a.status === "ACKNOWLEDGED") && (
                    <button
                      onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "REJECTED" })}
                      className="rounded border border-slate-700 px-2.5 py-1 text-slate-300 hover:bg-slate-800"
                    >
                      Reject
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
