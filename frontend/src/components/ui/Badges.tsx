import { Check, Copy } from "lucide-react";
import { useState } from "react";

type StatusTone = "ok" | "pending" | "danger" | "info" | "neutral";

export function StatusPill({ label, tone = "neutral" }: { label: string; tone?: StatusTone }) {
  const styles: Record<StatusTone, { bg: string; dot: string; text: string }> = {
    ok: { bg: "bg-[var(--teal-soft)]", dot: "bg-[var(--teal)]", text: "text-[var(--teal-ink)]" },
    pending: { bg: "bg-[var(--warning-soft)]", dot: "bg-[var(--warning)]", text: "text-[var(--warning-ink)]" },
    danger: { bg: "bg-[var(--crimson-soft)]", dot: "bg-[var(--crimson)]", text: "text-[var(--crimson-ink)]" },
    info: { bg: "bg-[var(--info-soft)]", dot: "bg-[var(--info)]", text: "text-[var(--info-ink)]" },
    neutral: { bg: "bg-[var(--card-muted)]", dot: "bg-[var(--ink-3)]", text: "text-[var(--ink-2)]" },
  };
  const s = styles[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${s.bg} ${s.text}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {label}
    </span>
  );
}

const BANK_VARS: Record<string, string> = {
  bank_0: "--bank-0",
  bank_1: "--bank-1",
  bank_2: "--bank-2",
  bank_3: "--bank-3",
  bank_4: "--bank-4",
  bank_5: "--bank-5",
};

export function getBankColorVar(bankId: string): string {
  return BANK_VARS[bankId] || "--info";
}

export function BankChip({ bankId }: { bankId: string }) {
  const cssVar = getBankColorVar(bankId);
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--card-muted)] px-2.5 py-0.5 font-mono text-[12px] font-medium text-[var(--ink)]">
      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: `var(${cssVar})` }} />
      {bankId}
    </span>
  );
}

export function ScoreBar({ score, threshold = 0.5 }: { score: number; threshold?: number }) {
  const pct = Math.max(0, Math.min(100, score * 100));
  const thrPct = Math.max(0, Math.min(100, threshold * 100));
  const flagged = score >= threshold;
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative h-2 w-24 overflow-hidden rounded-full bg-[var(--card-muted)]">
        <div
          className="h-full rounded-full transition-all"
          style={{
            width: `${pct}%`,
            backgroundColor: flagged ? "var(--crimson)" : "var(--teal)",
          }}
        />
        <span
          className="absolute top-0 bottom-0 w-0.5 bg-[var(--ink)]"
          style={{ left: `${thrPct}%` }}
          title={`Threshold ${threshold.toFixed(2)}`}
        />
      </div>
      <span className="font-mono text-[12px] tabular-nums text-[var(--ink)]">{score.toFixed(3)}</span>
    </div>
  );
}

export function CopyableToken({ token }: { token: string }) {
  const [copied, setCopied] = useState(false);
  const short = token.length > 14 ? `${token.slice(0, 6)}…${token.slice(-4)}` : token;

  const handleCopy = () => {
    navigator.clipboard?.writeText(token);
    setCopied(true);
    setTimeout(() => setCopied(false), 1200);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={token}
      className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--line)] bg-[var(--card-muted)] px-2 py-0.5 font-mono text-[12px] text-[var(--ink)] transition hover:border-[var(--line-strong)]"
    >
      <span>{short}</span>
      {copied ? <Check className="h-3 w-3 text-[var(--teal)]" /> : <Copy className="h-3 w-3 text-[var(--ink-3)]" />}
    </button>
  );
}

export function ProgressBar({ value, max = 100, label }: { value: number; max?: number; label?: string }) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  return (
    <div className="space-y-1.5">
      {label && <div className="text-[12px] font-medium text-[var(--ink-2)]">{label}</div>}
      <div className="relative h-3 w-full overflow-hidden rounded-full hatched-muted border border-[var(--line)]">
        <div
          className="h-full rounded-full transition-all duration-300"
          style={{ width: `${pct}%`, background: "var(--accent-grad)" }}
        />
      </div>
    </div>
  );
}

export function HealthDot({ ok, label }: { ok: boolean; label?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[13px] text-[var(--ink)]">
      <span className={`h-2 w-2 rounded-full ${ok ? "bg-[var(--teal)]" : "bg-[var(--crimson)]"}`} />
      {label && <span>{label}</span>}
    </span>
  );
}
