import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Save } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "../api";
import { StatusPill } from "../components/ui/Badges";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorState, Modal, Skeleton } from "../components/ui/Controls";

interface RuntimeSettings {
  num_banks: number;
  score_threshold: number;
  ring_window_seconds: number;
  seed: number;
}

export function SettingsPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["settings"], queryFn: () => apiFetch<RuntimeSettings>("/settings") });
  const [form, setForm] = useState<RuntimeSettings | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const [savedFlag, setSavedFlag] = useState(false);

  useEffect(() => {
    if (q.data) setForm(q.data);
  }, [q.data]);

  const saveMut = useMutation({
    mutationFn: () => apiFetch("/settings", { method: "PATCH", body: JSON.stringify(form) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setSavedFlag(true);
      setTimeout(() => setSavedFlag(false), 2500);
    },
  });

  const resetMut = useMutation({
    mutationFn: () => apiFetch("/settings/reset", { method: "POST" }),
    onSuccess: () => {
      setConfirmReset(false);
      qc.invalidateQueries({ queryKey: ["training-runs"] });
    },
  });

  if (q.isLoading || !form) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-12 gap-5">
          <Skeleton className="col-span-12 lg:col-span-7 h-80" />
          <Skeleton className="col-span-12 lg:col-span-5 h-56" />
        </div>
      </div>
    );
  }

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  const inputClass =
    "mt-1.5 w-full rounded-xl border border-[var(--line)] bg-[var(--card-muted)] px-3.5 py-2.5 text-sm font-mono text-[var(--ink)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]";

  return (
    <div className="space-y-5">
      <div>
        <h1 className="page-title">Settings</h1>
        <p className="mt-1 text-[15px] text-[var(--ink-2)]">
          Configure consortium defaults, ring assembly parameters, and stored training runs.
        </p>
      </div>

      <div className="grid grid-cols-12 gap-5">
        <Card
          className="col-span-12 lg:col-span-7"
          title="Consortium Defaults"
          subtitle="Persisted runtime configuration for replay and ring assembly"
          action={savedFlag ? <StatusPill label="Saved" tone="ok" /> : undefined}
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block text-xs font-medium text-[var(--ink-2)]">
              Number of Banks (3–6)
              <input
                type="number"
                min={3}
                max={6}
                value={form.num_banks}
                onChange={(e) => setForm({ ...form, num_banks: Number(e.target.value) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-[var(--ink-2)]">
              Default Score Threshold
              <input
                type="number"
                step="0.05"
                value={form.score_threshold}
                onChange={(e) => setForm({ ...form, score_threshold: Number(e.target.value) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-[var(--ink-2)]">
              Ring Assembly Window (seconds)
              <input
                type="number"
                value={form.ring_window_seconds}
                onChange={(e) => setForm({ ...form, ring_window_seconds: Number(e.target.value) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-[var(--ink-2)]">
              Random Seed
              <input
                type="number"
                value={form.seed}
                onChange={(e) => setForm({ ...form, seed: Number(e.target.value) })}
                className={inputClass}
              />
            </label>
          </div>
          <div className="mt-5">
            <Button variant="primary" loading={saveMut.isPending} onClick={() => saveMut.mutate()}>
              <Save className="h-4 w-4" />
              Save settings
            </Button>
          </div>
        </Card>

        <Card
          className="col-span-12 lg:col-span-5"
          title="Danger Zone"
          subtitle="Irreversible artifact cleanup"
          action={<StatusPill label="Destructive" tone="danger" />}
        >
          <div className="rounded-2xl border border-[var(--crimson)]/25 bg-[var(--crimson-soft)] p-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--crimson)]" />
              <p className="text-sm text-[var(--ink)]">
                Clear all stored training runs from <span className="font-mono">artifacts/runs/</span>.
                Benchmark summaries and dataset shards remain intact.
              </p>
            </div>
            <div className="mt-4">
              <Button variant="danger" onClick={() => setConfirmReset(true)}>
                Reset all runs
              </Button>
            </div>
          </div>
        </Card>
      </div>

      <Modal open={confirmReset} title="Delete all stored training runs?" onClose={() => setConfirmReset(false)}>
        <p className="text-sm text-[var(--ink-2)]">
          This permanently deletes all runs inside <span className="font-mono">artifacts/runs/</span>. You can
          re-run training anytime from the Training Lab.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmReset(false)}>
            Cancel
          </Button>
          <Button variant="danger" loading={resetMut.isPending} onClick={() => resetMut.mutate()}>
            Confirm delete all runs
          </Button>
        </div>
      </Modal>
    </div>
  );
}
