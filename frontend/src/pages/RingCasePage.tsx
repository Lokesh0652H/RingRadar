import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Copy, Download, Lock, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { apiFetch, RingCandidate } from "../api";
import { StageEdge, StageNode } from "../components/stage/NetworkCanvas";
import { Stage } from "../components/stage/Stage";
import { BankChip, CopyableToken, ScoreBar, StatusPill } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorState, Modal, Skeleton, Tabs } from "../components/ui/Controls";

interface AccountExplain {
  token: string;
  bank_id: string;
  score: number;
  top_features: Array<{ feature: string; attribution: number; scaled_value: number }>;
  reason_codes: Array<{ code: string; summary: string; evidence: Record<string, number> }>;
}

interface AdvisoryItem {
  advisory_id: string;
  ring_id: string;
  bank_id: string;
  status: string;
}

export function RingCasePage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [selectedBankView, setSelectedBankView] = useState<string>("ALL");
  const [revealedIds, setRevealedIds] = useState<Record<string, string>>({});
  const [expandedToken, setExpandedToken] = useState<string | null>(null);
  const [note, setNote] = useState("Recommended hold pending cross-bank AML review.");
  const [showFreezeModal, setShowFreezeModal] = useState(false);
  const [copiedJson, setCopiedJson] = useState(false);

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
    queryFn: () => apiFetch<AdvisoryItem[]>("/advisories"),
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

  const { stageNodes, stageEdges, visibleCount } = useMemo(() => {
    if (!ring) return { stageNodes: [], stageEdges: [], visibleCount: 0 };
    const visAccts =
      selectedBankView === "ALL"
        ? ring.accounts
        : ring.accounts.filter((t) => ring.node_banks?.[t] === selectedBankView);
    const visSet = new Set(visAccts);

    const nodes: StageNode[] = visAccts.map((tok) => ({
      id: tok,
      bank: ring.node_banks?.[tok] || "bank_0",
      score: ring.node_scores?.[tok] ?? 0.5,
      flagged: true,
      ringId: ring.ring_id,
    }));

    const edges: StageEdge[] = ring.edges
      .filter((e) => visSet.has(e.src_token) && visSet.has(e.dst_token))
      .map((e, idx) => ({
        id: `${ring.ring_id}_e_${idx}`,
        source: e.src_token,
        target: e.dst_token,
        srcBank: e.src_bank,
        dstBank: e.dst_bank,
        amount: e.amount,
        timestampSec: e.timestamp_sec,
      }));

    return { stageNodes: nodes, stageEdges: edges, visibleCount: visAccts.length };
  }, [ring, selectedBankView]);

  if (ringQ.isLoading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-[420px] w-full" />
      </div>
    );
  }
  if (ringQ.error) return <ErrorState error={ringQ.error} onRetry={() => ringQ.refetch()} />;
  if (!ring) return null;

  const ringAdvisories = (advQ.data || []).filter((a) => a.ring_id === ring.ring_id);
  const spanMin = Math.max(1, Math.round((ring.last_seen_sec - ring.first_seen_sec) / 60));

  return (
    <div className="space-y-5">
      {/* Header Summary Card */}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusPill label="Cross-Bank Ring" tone="danger" />
              <span className="font-mono text-[13px] text-[var(--ink-2)]">{ring.ring_id}</span>
            </div>
            <h1 className="page-title mt-2">Investigator Case View</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {ring.banks.map((b) => (
                <BankChip key={b} bankId={b} />
              ))}
              <span className="text-[13px] text-[var(--ink-2)]">
                · {ring.accounts.length} accounts · {spanMin}m window
              </span>
            </div>
          </div>

          <div className="flex flex-col items-start gap-4 md:items-end">
            <div className="text-left md:text-right">
              <div className="text-[12px] font-semibold text-[var(--ink-2)]">Amount at Risk</div>
              <div className="hero-number text-[var(--ink)]">
                {ring.amount_at_risk.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  navigator.clipboard?.writeText(JSON.stringify(ring, null, 2));
                  setCopiedJson(true);
                  setTimeout(() => setCopiedJson(false), 1500);
                }}
              >
                {copiedJson ? <CheckCircle2 className="h-3.5 w-3.5 text-[var(--teal)]" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedJson ? "Copied" : "Copy JSON"}
              </Button>
              <a
                href="/api/export/report/bee_eps8_42"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-[var(--card)] px-3 py-1.5 text-[13px] font-semibold text-[var(--ink)] hover:bg-[var(--card-muted)]"
              >
                <Download className="h-3.5 w-3.5" />
                Export PDF
              </a>
              <Button variant="accent" size="sm" onClick={() => setShowFreezeModal(true)}>
                <ShieldAlert className="h-3.5 w-3.5" />
                Generate freeze recommendation
              </Button>
            </div>
          </div>
        </div>
      </Card>

      {/* Hybrid Stage + Hop Timeline */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card
          className="lg:col-span-7"
          title="Cross-Bank Topology"
          subtitle={
            selectedBankView === "ALL"
              ? `Unified federated view across ${ring.banks.length} banks`
              : `${selectedBankView} sees ${visibleCount} of ${ring.accounts.length} accounts`
          }
          action={
            <Tabs
              tabs={[
                { value: "ALL", label: "Cross-bank" },
                ...ring.banks.map((b) => ({ value: b, label: `${b} only` })),
              ]}
              value={selectedBankView}
              onChange={setSelectedBankView}
            />
          }
        >
          <Stage
            nodes={stageNodes}
            edges={stageEdges}
            heightClass="h-[380px]"
            selectedRingId={ring.ring_id}
            enablePlayHops
          />
        </Card>

        <Card className="lg:col-span-5" title="Chronological Hop Timeline" subtitle="Time deltas between transfers">
          <div tabIndex={0} className="max-h-[380px] space-y-3 overflow-y-auto pr-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]">
            {ring.edges.map((e, idx) => {
              const prevTs = idx > 0 ? ring.edges[idx - 1].timestamp_sec : e.timestamp_sec;
              const deltaSec = Math.max(0, e.timestamp_sec - prevTs);
              return (
                <div
                  key={idx}
                  className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--card-muted)]/60 p-3 text-[13px]"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <BankChip bankId={e.src_bank} />
                      <ArrowRight className="h-3.5 w-3.5 text-[var(--ink-3)]" />
                      <BankChip bankId={e.dst_bank} />
                    </div>
                    <div className="font-mono text-[12px] text-[var(--ink-2)]">
                      {e.src_token.slice(0, 8)} → {e.dst_token.slice(0, 8)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono font-bold tabular-nums text-[var(--ink)]">
                      {e.amount.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </div>
                    <div className="font-mono text-[12px] text-[var(--accent-ink)]">
                      {idx === 0 ? "t=0" : `+${Math.floor(deltaSec / 60)}m ${deltaSec % 60}s`}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      {/* Flagged Accounts & Two-Layer Explanation */}
      <Card
        title="Flagged Accounts & Attribution"
        subtitle="Gradient x Input attributions and observed-window behavioural reason codes"
      >
        <div className="space-y-3">
          {ring.accounts.map((tok) => {
            const bank = ring.node_banks?.[tok] || "bank_0";
            const score = ring.node_scores?.[tok] ?? 0;
            const isExpanded = expandedToken === tok;
            return (
              <div key={tok} className="rounded-2xl border border-[var(--line)] bg-[var(--card-muted)]/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex flex-wrap items-center gap-3">
                    <CopyableToken token={tok} />
                    <BankChip bankId={bank} />
                    <ScoreBar score={score} threshold={0.35} />
                    {revealedIds[tok] && (
                      <span className="rounded-full bg-[var(--warning-soft)] px-2.5 py-0.5 font-mono text-[12px] font-semibold text-[var(--warning-ink)]">
                        Raw ID: {revealedIds[tok]}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setExpandedToken(isExpanded ? null : tok)}
                    >
                      {isExpanded ? "Hide explanation" : "Why flagged"}
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => revealMut.mutate(tok)}>
                      <Lock className="h-3.5 w-3.5" />
                      Reveal at owning bank
                    </Button>
                  </div>
                </div>

                {isExpanded && explQ.data && explQ.data.token === tok && (
                  <div className="mt-4 grid grid-cols-1 gap-4 border-t border-[var(--line)] pt-4 md:grid-cols-2">
                    <div className="space-y-2">
                      <div className="text-[12px] font-semibold text-[var(--ink-2)]">Behavioural Reason Codes</div>
                      {explQ.data.reason_codes.map((rc) => (
                        <div key={rc.code} className="rounded-xl bg-[var(--card)] p-3 text-[13px] border border-[var(--line)]">
                          <div className="font-mono text-[12px] font-semibold text-[var(--crimson-ink)]">{rc.code}</div>
                          <div className="mt-0.5 text-[var(--ink)]">{rc.summary}</div>
                        </div>
                      ))}
                    </div>
                    <div className="space-y-2">
                      <div className="text-[12px] font-semibold text-[var(--ink-2)]">Top Feature Attributions</div>
                      {explQ.data.top_features.map((tf) => {
                        const pos = tf.attribution >= 0;
                        const wPct = Math.min(100, Math.abs(tf.attribution) * 200);
                        return (
                          <div key={tf.feature} className="flex items-center justify-between gap-3 text-[12px]">
                            <span className="font-mono text-[var(--ink)]">{tf.feature}</span>
                            <div className="flex items-center gap-2">
                              <div className="h-2 w-24 overflow-hidden rounded-full bg-[var(--card)]">
                                <div
                                  className="h-full rounded-full"
                                  style={{
                                    width: `${wPct}%`,
                                    backgroundColor: pos ? "var(--crimson)" : "var(--teal)",
                                  }}
                                />
                              </div>
                              <span className="w-16 text-right font-mono tabular-nums text-[var(--ink-2)]">
                                {tf.attribution.toFixed(4)}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </Card>

      {ringAdvisories.length > 0 && (
        <Card title="Live Advisory Status Tracker">
          <div className="flex flex-wrap gap-3">
            {ringAdvisories.map((a) => (
              <div
                key={a.advisory_id}
                className="flex items-center gap-3 rounded-2xl border border-[var(--line)] bg-[var(--card-muted)] px-4 py-2.5"
              >
                <BankChip bankId={a.bank_id} />
                <StatusPill
                  label={a.status}
                  tone={a.status === "FROZEN" ? "ok" : a.status === "ACKNOWLEDGED" ? "info" : "pending"}
                />
              </div>
            ))}
          </div>
        </Card>
      )}

      <Modal open={showFreezeModal} title="Generate Freeze Recommendation" onClose={() => setShowFreezeModal(false)}>
        <div className="space-y-4">
          <p className="text-[13px] text-[var(--ink-2)]">
            Dispatches per-bank freeze advisories for {ring.banks.join(", ")} (ring confidence{" "}
            {ring.ring_score.toFixed(3)}). Final freezing remains a bank-side decision.
          </p>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={3}
            className="w-full rounded-2xl border border-[var(--line-strong)] bg-[var(--card-muted)] p-3 text-[13px] text-[var(--ink)] focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowFreezeModal(false)}>
              Cancel
            </Button>
            <Button variant="accent" loading={freezeMut.isPending} onClick={() => freezeMut.mutate()}>
              Send to banks
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
