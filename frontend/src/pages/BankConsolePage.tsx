import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, ShieldCheck } from "lucide-react";
import { useMemo } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { apiFetch, RingCandidate } from "../api";
import { Stage } from "../components/stage/Stage";
import { StageEdge, StageNode } from "../components/stage/NetworkCanvas";
import { BankChip, CopyableToken, ScoreBar, StatusPill, getBankColorVar } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card, StatTile } from "../components/ui/Card";
import { EmptyState, ErrorState, Select, Skeleton } from "../components/ui/Controls";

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

const STATUS_TONE: Record<string, "pending" | "info" | "danger" | "neutral"> = {
  PENDING: "pending",
  ACKNOWLEDGED: "info",
  FROZEN: "danger",
  REJECTED: "neutral",
};

export function BankConsolePage() {
  const { id = "bank_0" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const partQ = useQuery({
    queryKey: ["partition-summary"],
    queryFn: () =>
      apiFetch<{
        banks: Record<string, { num_nodes: number; intra_edges_total: number; cross_bank_edges_total: number }>;
      }>("/partition/summary"),
  });

  const advQ = useQuery({
    queryKey: ["advisories", id],
    queryFn: () => apiFetch<Advisory[]>(`/advisories?bank_id=${id}`),
  });

  const ringsQ = useQuery({
    queryKey: ["bank-rings-preview"],
    queryFn: () => apiFetch<RingCandidate[]>("/rings?limit=50"),
    retry: false,
  });

  const patchMut = useMutation({
    mutationFn: ({ advId, status }: { advId: string; status: string }) =>
      apiFetch(`/advisories/${advId}`, {
        method: "PATCH",
        body: JSON.stringify({ bank_id: id, status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["advisories"] }),
  });

  const banks = partQ.data?.banks ? Object.keys(partQ.data.banks) : ["bank_0", "bank_1", "bank_2", "bank_3"];
  const bankMeta = partQ.data?.banks?.[id];
  const advisories = advQ.data || [];

  const { stageNodes, stageEdges } = useMemo(() => {
    const rings = (ringsQ.data || []).filter((r) => r.banks.includes(id));
    const nodeMap = new Map<string, StageNode>();
    const edges: StageEdge[] = [];
    for (const ring of rings.slice(0, 6)) {
      for (const acc of ring.accounts) {
        const b = ring.node_banks[acc] || id;
        const isLocal = b === id;
        nodeMap.set(acc, {
          id: acc,
          bank: b,
          score: ring.node_scores[acc] ?? 0.5,
          flagged: isLocal && (ring.node_scores[acc] ?? 0) >= 0.5,
          reason: isLocal ? "Local account" : "Pseudonymous remote token",
        });
      }
      ring.edges.forEach((e, idx) => {
        if (e.src_bank === id || e.dst_bank === id) {
          edges.push({
            id: `${ring.ring_id}-${idx}`,
            source: e.src_token,
            target: e.dst_token,
            srcBank: e.src_bank,
            dstBank: e.dst_bank,
            amount: e.amount,
            timestampSec: e.timestamp_sec,
          });
        }
      });
    }
    return { stageNodes: Array.from(nodeMap.values()), stageEdges: edges };
  }, [ringsQ.data, id]);

  if (advQ.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-12 gap-5">
          <Skeleton className="col-span-12 md:col-span-4 h-36" />
          <Skeleton className="col-span-12 md:col-span-4 h-36" />
          <Skeleton className="col-span-12 md:col-span-4 h-36" />
        </div>
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (advQ.error) return <ErrorState error={advQ.error} onRetry={() => advQ.refetch()} />;

  return (
    <div className="space-y-5">
      <div
        className="bento-card flex flex-wrap items-center justify-between gap-4 p-6"
        style={{ borderTop: `4px solid ${getBankColorVar(id)}` }}
      >
        <div>
          <div className="flex items-center gap-3">
            <BankChip bankId={id} />
            <span className="text-xs font-medium text-[var(--ink-3)]">Enclave View</span>
          </div>
          <h1 className="page-title mt-2">Bank Console: {id}</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Remote counterparties appear strictly as pseudonymous HMAC tokens. Freezing is a bank-side decision.
          </p>
        </div>

        <div className="w-44">
          <Select
            label="Active Bank"
            value={id}
            onChange={(v) => navigate(`/banks/${v}`)}
            options={banks.map((b) => ({ value: b, label: b }))}
          />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-5">
        <StatTile
          className="col-span-12 md:col-span-4"
          label="Local Accounts"
          value={bankMeta ? bankMeta.num_nodes.toLocaleString() : "—"}
          emptyReason="Run bank partitioning in Data & Banks"
          caption="Accounts hosted inside this bank"
          icon={<Building2 className="h-4 w-4" />}
        />
        <StatTile
          className="col-span-12 md:col-span-4"
          label="Intra-Bank Edges"
          value={bankMeta ? bankMeta.intra_edges_total.toLocaleString() : "—"}
          emptyReason="Run bank partitioning in Data & Banks"
          caption="Transfers wholly within this bank"
        />
        <StatTile
          className="col-span-12 md:col-span-4"
          label="Cross-Bank Boundary Edges"
          value={bankMeta ? bankMeta.cross_bank_edges_total.toLocaleString() : "—"}
          emptyReason="Run bank partitioning in Data & Banks"
          delta={
            advisories.length > 0
              ? `${advisories.length} ${advisories.length === 1 ? "advisory" : "advisories"}`
              : undefined
          }
          deltaTone="neutral"
          caption="Transfers crossing to peer banks"
        />
      </div>

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 lg:col-span-5">
          <Card
            title={`What ${id} can see`}
            subtitle="Local accounts + pseudonymous cross-bank boundary hops"
          >
            <Stage
              nodes={stageNodes}
              edges={stageEdges}
              heightClass="h-[380px]"
              emptyMessage={`No active cross-bank rings touching ${id} in the current replay.`}
            />
          </Card>
        </div>

        <div className="col-span-12 lg:col-span-7">
          <Card
            title={`Incoming Freeze Advisories (${advisories.length})`}
            subtitle="Coordinator recommendations awaiting bank-side action"
          >
            {advisories.length === 0 ? (
              <EmptyState
                icon={<ShieldCheck className="h-6 w-6" />}
                message="No freeze advisories. Rings touching this bank will appear here."
                action={
                  <Button variant="secondary" onClick={() => navigate("/radar")}>
                    Open Live Radar
                  </Button>
                }
              />
            ) : (
              <div className="space-y-3">
                {advisories.map((a) => (
                  <div
                    key={a.advisory_id}
                    className="rounded-2xl border border-[var(--line)] bg-[var(--card-muted)] p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <CopyableToken token={a.advisory_id} />
                        <button
                          type="button"
                          onClick={() => navigate(`/cases/${a.ring_id}`)}
                          className="font-mono text-xs font-semibold text-[var(--accent-ink)] hover:underline"
                        >
                          Ring {a.ring_id}
                        </button>
                      </div>
                      <StatusPill label={a.status} tone={STATUS_TONE[a.status] || "neutral"} />
                    </div>

                    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <div className="text-xs text-[var(--ink-3)]">Confidence</div>
                        <div className="mt-1">
                          <ScoreBar score={a.confidence} />
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-[var(--ink-3)]">Amount at Risk</div>
                        <div className="mt-0.5 font-mono text-sm font-bold tabular-nums text-[var(--ink)]">
                          ${a.amount_at_risk.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-1.5">
                      {a.accounts.map((acc) => (
                        <CopyableToken key={acc} token={acc} />
                      ))}
                    </div>

                    {a.note && <p className="mt-2 text-xs text-[var(--ink-2)]">{a.note}</p>}

                    <div className="mt-3 flex flex-wrap gap-2">
                      {a.status === "PENDING" && (
                        <Button
                          size="sm"
                          variant="primary"
                          loading={patchMut.isPending}
                          onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "ACKNOWLEDGED" })}
                        >
                          Acknowledge
                        </Button>
                      )}
                      {a.status === "ACKNOWLEDGED" && (
                        <Button
                          size="sm"
                          variant="danger"
                          loading={patchMut.isPending}
                          onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "FROZEN" })}
                        >
                          Freeze
                        </Button>
                      )}
                      {(a.status === "PENDING" || a.status === "ACKNOWLEDGED") && (
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={patchMut.isPending}
                          onClick={() => patchMut.mutate({ advId: a.advisory_id, status: "REJECTED" })}
                        >
                          Reject
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
