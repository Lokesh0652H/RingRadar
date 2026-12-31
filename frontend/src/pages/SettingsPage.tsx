import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch } from "../api";
import { ErrorState, LoadingState } from "../components/StateBox";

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

  useEffect(() => {
    if (q.data) setForm(q.data);
  }, [q.data]);

  const saveMut = useMutation({
    mutationFn: () => apiFetch("/settings", { method: "PATCH", body: JSON.stringify(form) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }),
  });

  const resetMut = useMutation({
    mutationFn: () => apiFetch("/settings/reset", { method: "POST" }),
    onSuccess: () => {
      setConfirmReset(false);
      qc.invalidateQueries({ queryKey: ["training-runs"] });
    },
  });

  if (q.isLoading || !form) return <LoadingState message="Loading settings..." />;
  if (q.error) return <ErrorState error={q.error} />;

  return (
    <div className="max-w-xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Settings</h1>
        <p className="text-sm text-slate-400">Configure consortium defaults and manage stored runs.</p>
      </div>

      <div className="space-y-4 rounded-lg border border-slate-800 bg-slate-900/60 p-5 text-xs">
        <label className="block text-slate-300">
          Number of Banks (3–6)
          <input
            type="number"
            min={3}
            max={6}
            value={form.num_banks}
            onChange={(e) => setForm({ ...form, num_banks: Number(e.target.value) })}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2"
          />
        </label>
        <label className="block text-slate-300">
          Default Score Threshold
          <input
            type="number"
            step="0.05"
            value={form.score_threshold}
            onChange={(e) => setForm({ ...form, score_threshold: Number(e.target.value) })}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2"
          />
        </label>
        <label className="block text-slate-300">
          Ring Assembly Window (seconds)
          <input
            type="number"
            value={form.ring_window_seconds}
            onChange={(e) => setForm({ ...form, ring_window_seconds: Number(e.target.value) })}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2"
          />
        </label>
        <label className="block text-slate-300">
          Random Seed
          <input
            type="number"
            value={form.seed}
            onChange={(e) => setForm({ ...form, seed: Number(e.target.value) })}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2"
          />
        </label>
        <button
          onClick={() => saveMut.mutate()}
          className="rounded-md bg-emerald-600 px-4 py-2 font-medium text-white hover:bg-emerald-500"
        >
          Save settings
        </button>
      </div>

      <div className="rounded-lg border border-rose-900/60 bg-rose-950/20 p-5">
        <h2 className="text-sm font-semibold text-rose-300">Danger Zone</h2>
        <p className="mt-1 text-xs text-slate-400">Clear all stored training runs from artifacts/runs/.</p>
        {!confirmReset ? (
          <button
            onClick={() => setConfirmReset(true)}
            className="mt-3 rounded border border-rose-700 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-950"
          >
            Reset all runs
          </button>
        ) : (
          <div className="mt-3 flex gap-2">
            <button
              onClick={() => resetMut.mutate()}
              className="rounded bg-rose-600 px-3 py-1.5 text-xs font-medium text-white"
            >
              Confirm delete all runs
            </button>
            <button
              onClick={() => setConfirmReset(false)}
              className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
            >
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
