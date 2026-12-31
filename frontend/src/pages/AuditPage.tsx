import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Eye, FileCheck2, Lock, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { apiFetch } from "../api";
import { CopyableToken, StatusPill } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, Skeleton } from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";

interface AuditEntry {
  id: number;
  timestamp_utc: string;
  actor: string;
  action: string;
  target: string;
  details: Record<string, unknown>;
  entry_hash: string;
}

function actionIcon(action: string) {
  if (action.includes("REVEAL")) return <Eye className="h-3.5 w-3.5 text-[var(--accent)]" />;
  if (action.includes("FREEZE") || action.includes("FROZEN"))
    return <Lock className="h-3.5 w-3.5 text-[var(--crimson)]" />;
  return <FileCheck2 className="h-3.5 w-3.5 text-[var(--teal)]" />;
}

export function AuditPage() {
  const [verifyRes, setVerifyRes] = useState<{ valid: boolean; entries: number } | null>(null);
  const [verifying, setVerifying] = useState(false);

  const q = useQuery({
    queryKey: ["audit"],
    queryFn: () => apiFetch<AuditEntry[]>("/audit?limit=100"),
  });

  async function handleVerify() {
    setVerifying(true);
    try {
      const res = await apiFetch<{ valid: boolean; entries: number }>("/audit/verify");
      setVerifyRes(res);
    } finally {
      setVerifying(false);
    }
  }

  const columns: ColumnDef<AuditEntry>[] = [
    {
      key: "id",
      header: "ID",
      align: "right",
      render: (e) => <span className="font-mono text-xs tabular-nums text-[var(--ink-3)]">#{e.id}</span>,
    },
    {
      key: "action",
      header: "Event",
      render: (e) => (
        <div className="flex items-center gap-2">
          {actionIcon(e.action)}
          <StatusPill
            label={e.action}
            tone={e.action.includes("FREEZE") ? "danger" : e.action.includes("REVEAL") ? "pending" : "info"}
          />
        </div>
      ),
    },
    {
      key: "actor",
      header: "Actor",
      render: (e) => <span className="text-sm font-medium text-[var(--ink)]">{e.actor}</span>,
    },
    {
      key: "target",
      header: "Target",
      render: (e) => <CopyableToken token={e.target} />,
    },
    {
      key: "hash",
      header: "Chain Hash",
      render: (e) => <CopyableToken token={e.entry_hash} />,
    },
    {
      key: "time",
      header: "Timestamp (UTC)",
      align: "right",
      render: (e) => <span className="font-mono text-xs tabular-nums text-[var(--ink-2)]">{e.timestamp_utc}</span>,
    },
  ];

  if (q.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  const entries = q.data || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Audit Log</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            SHA-256 hash-chained record of account reveals, freeze recommendations, and bank decisions.
          </p>
        </div>
        <Button variant="primary" loading={verifying} onClick={handleVerify}>
          <CheckCircle2 className="h-4 w-4" />
          Verify chain integrity
        </Button>
      </div>

      {verifyRes && (
        <div
          className={`bento-card flex items-center gap-3 p-4 text-sm font-semibold ${
            verifyRes.valid
              ? "border-[var(--teal)]/40 bg-[var(--teal-soft)] text-[var(--teal)]"
              : "border-[var(--crimson)]/40 bg-[var(--crimson-soft)] text-[var(--crimson)]"
          }`}
        >
          {verifyRes.valid ? (
            <CheckCircle2 className="h-5 w-5 shrink-0" />
          ) : (
            <ShieldAlert className="h-5 w-5 shrink-0" />
          )}
          <span>
            {verifyRes.valid
              ? `Chain integrity VERIFIED across ${verifyRes.entries} hash-chained entries.`
              : "Chain integrity FAILED — hash mismatch detected!"}
          </span>
        </div>
      )}

      {entries.length === 0 ? (
        <EmptyState
          icon={<FileCheck2 className="h-6 w-6" />}
          message="No audit entries recorded yet. Account reveals and freeze advisories will appear here."
        />
      ) : (
        <Card title="Chained Audit Events" subtitle={`Showing latest ${entries.length} entries`}>
          <DataTable
            data={entries}
            columns={columns}
            rowKey={(e) => String(e.id)}
            searchable
            searchPlaceholder="Search actor, action, or target..."
            searchFilter={(e, qStr) =>
              e.actor.toLowerCase().includes(qStr) ||
              e.action.toLowerCase().includes(qStr) ||
              e.target.toLowerCase().includes(qStr)
            }
          />
        </Card>
      )}
    </div>
  );
}
