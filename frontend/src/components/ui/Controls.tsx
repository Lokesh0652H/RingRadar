import React from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

export function Select({
  label,
  value,
  onChange,
  options,
  darkSurface = false,
  className = "",
}: {
  label?: string;
  value: string;
  onChange: (val: string) => void;
  options: Array<{ value: string; label: string }>;
  darkSurface?: boolean;
  className?: string;
}) {
  return (
    <label
      className={`inline-flex flex-col gap-1 text-[12px] font-semibold ${
        darkSurface ? "text-[var(--stage-ink-2)]" : "text-[var(--ink-2)]"
      } ${className}`}
    >
      {label && <span>{label}</span>}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={`rounded-xl border px-3 py-2 text-[13px] font-medium focus:outline-none ${
          darkSurface
            ? "border-[var(--stage-line)] bg-[var(--stage-bg)] text-[var(--stage-ink)]"
            : "border-[var(--line-strong)] bg-[var(--card)] text-[var(--ink)]"
        }`}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function Slider({
  label,
  value,
  min,
  max,
  step,
  format = (v) => String(v),
  darkSurface = false,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format?: (v: number) => string;
  darkSurface?: boolean;
  onChange: (v: number) => void;
}) {
  return (
    <label
      className={`flex flex-col gap-1.5 text-[12px] font-semibold ${
        darkSurface ? "text-[var(--stage-ink-2)]" : "text-[var(--ink-2)]"
      }`}
    >
      <div className="flex items-center justify-between">
        <span>{label}</span>
        <span className={`font-mono text-[12px] ${darkSurface ? "text-[var(--stage-ink)]" : "text-[var(--ink)]"}`}>
          {format(value)}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-[var(--accent)]"
      />
    </label>
  );
}

export function Toggle({
  label,
  checked,
  onChange,
  darkSurface = false,
  title,
}: {
  label: string;
  checked: boolean;
  onChange: (val: boolean) => void;
  darkSurface?: boolean;
  title?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      title={title}
      onClick={() => onChange(!checked)}
      className={`inline-flex items-center gap-2.5 text-[13px] font-medium ${
        darkSurface ? "text-[var(--stage-ink)]" : "text-[var(--ink)]"
      }`}
    >
      <span
        className={`relative inline-flex h-5 w-9 items-center rounded-full transition ${
          checked ? "bg-[var(--accent)]" : "bg-[var(--line-strong)]"
        }`}
      >
        <span
          className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition ${
            checked ? "translate-x-4.5" : "translate-x-1"
          }`}
        />
      </span>
      <span>{label}</span>
    </button>
  );
}

export function Stepper({
  steps,
}: {
  steps: Array<{ label: string; detail?: string; done: boolean; active?: boolean }>;
}) {
  return (
    <div className="space-y-3">
      {steps.map((s, idx) => (
        <div key={s.label} className="flex items-start gap-3">
          <div
            className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[12px] font-bold ${
              s.done
                ? "bg-[var(--teal-soft)] text-[var(--teal)]"
                : s.active
                  ? "bg-[var(--accent-soft)] text-[var(--accent-ink)]"
                  : "bg-[var(--card-muted)] text-[var(--ink-3)]"
            }`}
          >
            {s.done ? <CheckCircle2 className="h-4 w-4" /> : idx + 1}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-[var(--ink)]">{s.label}</div>
            {s.detail && <div className="text-[12px] text-[var(--ink-2)]">{s.detail}</div>}
          </div>
        </div>
      ))}
    </div>
  );
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: Array<{ value: T; label: string }>;
  value: T;
  onChange: (val: T) => void;
}) {
  return (
    <div className="inline-flex gap-1 border-b border-[var(--line)]">
      {tabs.map((t) => {
        const active = t.value === value;
        return (
          <button
            key={t.value}
            type="button"
            onClick={() => onChange(t.value)}
            className={`border-b-2 px-3 py-2 text-[13px] font-semibold transition ${
              active
                ? "border-[var(--accent)] text-[var(--ink)]"
                : "border-transparent text-[var(--ink-2)] hover:text-[var(--ink)]"
            }`}
          >
            {t.label}
          </button>
        );
      })}
    </div>
  );
}

export function Tooltip({ text, children }: { text: string; children: React.ReactNode }) {
  return (
    <span className="group relative inline-flex items-center gap-1" title={text}>
      {children}
      <Info className="h-3.5 w-3.5 text-[var(--ink-3)]" />
    </span>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-[24px] border border-[var(--line)] bg-[var(--card)] p-6 shadow-[var(--shadow-float)]">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-[17px] font-bold text-[var(--ink)]">{title}</h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-full p-1.5 text-[var(--ink-2)] hover:bg-[var(--card-muted)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function EmptyState({
  icon,
  message,
  action,
}: {
  icon?: React.ReactNode;
  message: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-[var(--line-strong)] bg-[var(--card-muted)]/60 p-8 text-center">
      {icon && <div className="text-[var(--ink-3)]">{icon}</div>}
      <p className="max-w-md text-[14px] text-[var(--ink-2)]">{message}</p>
      {action}
    </div>
  );
}

export function Skeleton({ className = "h-24 w-full" }: { className?: string }) {
  return <div className={`animate-pulse rounded-[20px] bg-[var(--card-muted)] ${className}`} />;
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-[var(--crimson)]/40 bg-[var(--crimson-soft)] p-4 text-[13px] text-[var(--crimson-ink)]">
      <div className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{msg}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-full bg-[var(--crimson)] px-3 py-1 text-[12px] font-semibold text-white"
        >
          Retry
        </button>
      )}
    </div>
  );
}
