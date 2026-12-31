import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import cytoscape from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { apiFetch, RingCandidate } from "../api";
import { ErrorState, LoadingState } from "../components/StateBox";

interface AccountExplain {
  token: string;
  bank_id: string;
  score: number;
  top_features: Array<{ feature: string; attribution: number; scaled_value: number }>;
  reason_codes: Array<{ code: string; summary: string; evidence: Record<string, number> }>;
}

const BANK_COLORS: Record<string, string> = {
  bank_0: "#38bdf8",
  bank_1: "#a78bfa",
  bank_2: "#f59e0b",
  bank_3: "#10b981",
};

export function RingCasePage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const cyRef = useRef<HTMLDivElement>(null);
  const [selectedBankView, setSelectedBankView] = useState<string>("ALL");
  const [revealedIds, setRevealedIds] = useState<Record<string, string>>({});
  const [expandedToken, setExpandedToken] = useState<string | null>(null);
  const [note, setNote] = useState("Recommended hold pending AML review");
  const [showFreezeModal, setShowFreezeModal] = useState(false);

  const ringQ = useQuery({
    queryKey: ["ring", id],
    queryFn: () => apiFetch<RingCandidate>(`/rings/${id}`),
    enabled: Boolean(id),
  });

  const explQ = useQuery({
    queryKey: ["account-explain", expandedToken],
    queryFn: () => apiFetch<AccountExplain>(`/accounts/${expandedToken}`),
    enabled: Boolean(expandedToken),
  });

  const advQ = useQuery({
    queryKey: ["advisories"],
    queryFn: () => apiFetch<Array<{ advisory_id: string; ring_id: string; bank_id: string; status: string }>>("/advisories"),
  });

  const revealMut = useMutation({
    mutationFn: (token: string) =>
      apiFetch<{ token: string; raw_account_id: string }>(`/accounts/${token}/reveal`, { method: "POST" }),
    onSuccess: (data) => setRevealedIds((p) => ({ ...p, [data.token]: data.raw_account_id })),
  });

  const freezeMut = useMutation({
    mutationFn: () =>
      apiFetch(`/rings/${id}/freeze-recommendation`, {
        method: "POST",
        body: JSON.stringify({ note, run_id: "bee_eps8_42" }),
      }),
    onSuccess: () => {
      setShowFreezeModal(false);
      qc.invalidateQueries({ queryKey: ["advisories"] });
    },
  });

  const ring = ringQ.data;

  useEffect(() => {
    if (!cyRef.current || !ring) return;
    const filteredEdges =
      selectedBankView === "ALL"
        ? ring.edges
        : ring.edges.filter((e) => e.src_bank === selectedBankView || e.dst_bank === selectedBankView);

    const visibleNodes =
      selectedBankView === "ALL"
        ? ring.accounts
        : ring.accounts.filter((t) => ring.node_banks?.[t] === selectedBankView);

    const elements: cytoscape.ElementDefinition[] = [
      ...visibleNodes.map((tok) => ({
        data: {
          id: tok,
          label: `${tok.slice(0, 8)} (${ring.node_banks?.[tok] || "?"})`,
          color: BANK_COLORS[ring.node_banks?.[tok] || "bank_0"] || "#94a3b8",
        },
      })),
      ...filteredEdges
        .filter((e) => visibleNodes.includes(e.src_token) && visibleNodes.includes(e.dst_token))
        .map((e) => ({
          data: { source: e.src_token, target: e.dst_token, label: `${e.amount.toFixed(0)}` },
        })),
    ];

    const cy = cytoscape({
      container: cyRef.current,
      elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            label: "data(label)",
            color: "#f8fafc",
            "font-size": "10px",
            width: 30,
            height: 30,
          },
        },
        {
          selector: "edge",
          style: {
            width: 2,
            "line-color": "#64748b",
            "target-arrow-color": "#94a3b8",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            label: "data(label)",
            color: "#cbd5e1",
            "font-size": "9px",
          },
        },
      ],
      layout: { name: "circle" },
    });
    return () => cy.destroy();
  }, [ring, selectedBankView]);

  if (ringQ.isLoading) return <LoadingState message="Loading ring case..." />;
  if (ringQ.error) return <ErrorState error={ringQ.error} />;
  if (!ring) return null;

  const ringAdvisories = (advQ.data || []).filter((a) => a.ring_id === ring.ring_id);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Investigator Case: {ring.ring_id}</h1>
          <p className="text-sm text-slate-400">
            Banks: {ring.banks.join(", ")} • Ring score: {ring.ring_score.toFixed(3)} • Amount at risk:{" "}
            {ring.amount_at_risk.toLocaleString(undefined, { maximumFractionDigits: 2 })}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => navigator.clipboard.writeText(JSON.stringify(ring, null, 2))}
            className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            Copy case JSON
          </button>
          <a
            href="/api/export/report/bee_eps8_42"
            target="_blank"
            rel="noreferrer"
            className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            Export case (PDF)
          </a>
          <button
            onClick={() => setShowFreezeModal(true)}
            className="rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
          >
            Generate freeze recommendation
          </button>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-sm font-semibold text-white">Cross-Bank vs Single-Bank View</span>
          <div className="flex gap-1.5">
            <button
              onClick={() => setSelectedBankView("ALL")}
              className={`rounded px-2.5 py-1 text-xs ${
                selectedBankView === "ALL" ? "bg-emerald-600 text-white" : "bg-slate-800 text-slate-300"
              }`}
            >
              Cross-Bank View
            </button>
            {ring.banks.map((b) => (
              <button
                key={b}
                onClick={() => setSelectedBankView(b)}
                className={`rounded px-2.5 py-1 text-xs ${
                  selectedBankView === b ? "bg-emerald-600 text-white" : "bg-slate-800 text-slate-300"
                }`}
              >
                {b} only
              </button>
            ))}
          </div>
        </div>
        <div ref={cyRef} className="h-72 w-full rounded bg-slate-950" />
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="mb-3 text-sm font-semibold text-white">Flagged Accounts</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Token</th>
                <th className="py-2">Bank</th>
                <th className="py-2">Score</th>
                <th className="py-2">Raw ID (Audit-logged)</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {ring.accounts.map((tok) => (
                <tr key={tok} className="border-b border-slate-800/50">
                  <td className="py-2 font-mono text-emerald-300">{tok}</td>
                  <td className="py-2">{ring.node_banks?.[tok]}</td>
                  <td className="py-2">{(ring.node_scores?.[tok] ?? 0).toFixed(4)}</td>
                  <td className="py-2 font-mono text-amber-300">{revealedIds[tok] || "••••••••"}</td>
                  <td className="flex gap-2 py-2">
                    <button
                      onClick={() => setExpandedToken(expandedToken === tok ? null : tok)}
                      className="rounded border border-slate-700 px-2 py-1 text-[11px] hover:bg-slate-800"
                    >
                      Why flagged
                    </button>
                    <button
                      onClick={() => revealMut.mutate(tok)}
                      className="rounded border border-amber-700/70 px-2 py-1 text-[11px] text-amber-300 hover:bg-amber-950/40"
                    >
                      Reveal at owning bank
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {expandedToken && explQ.data && (
          <div className="mt-4 rounded border border-slate-700 bg-slate-950 p-4 text-xs">
            <div className="font-semibold text-white">Explanation for {expandedToken}</div>
            <div className="mt-2 space-y-1">
              {explQ.data.reason_codes.map((rc) => (
                <div key={rc.code} className="text-emerald-300">
                  [{rc.code}] {rc.summary}
                </div>
              ))}
            </div>
            <div className="mt-3 grid grid-cols-1 gap-1.5 md:grid-cols-5">
              {explQ.data.top_features.map((tf) => (
                <div key={tf.feature} className="rounded border border-slate-800 p-2">
                  <div className="font-mono text-[11px] text-slate-300">{tf.feature}</div>
                  <div className="text-xs text-sky-400">attr: {tf.attribution.toFixed(4)}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {ringAdvisories.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-2 text-sm font-semibold text-white">Freeze Advisory Status</h2>
          <div className="flex flex-wrap gap-3 text-xs">
            {ringAdvisories.map((a) => (
              <div key={a.advisory_id} className="rounded border border-slate-700 bg-slate-950 px-3 py-2">
                <span className="font-mono text-slate-300">{a.bank_id}</span>:{" "}
                <span className="font-semibold text-emerald-400">{a.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {showFreezeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-lg border border-slate-700 bg-slate-900 p-5 space-y-4">
            <h3 className="text-base font-semibold text-white">Send Freeze Advisories</h3>
            <p className="text-xs text-slate-400">
              Creates per-bank advisories for {ring.banks.join(", ")} (confidence {ring.ring_score.toFixed(3)}).
            </p>
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={3}
              className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-xs text-slate-100"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setShowFreezeModal(false)}
                className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={() => freezeMut.mutate()}
                disabled={freezeMut.isPending}
                className="rounded bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
              >
                Send to banks
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
