import React from "react";

export function Card({
  title,
  subtitle,
  action,
  live,
  className = "",
  children,
}: {
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  live?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      className={`rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-5 md:p-6 shadow-[var(--shadow-card)] ${className}`}
    >
      {(title || subtitle || action || live) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              {title && <h2 className="text-[16px] font-bold tracking-tight text-[var(--ink)]">{title}</h2>}
              {live && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--crimson-soft)] px-2.5 py-0.5 text-[12px] font-semibold text-[var(--crimson-ink)]">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--crimson)]" />
                  LIVE
                </span>
              )}
            </div>
            {subtitle && <p className="mt-0.5 text-[13px] text-[var(--ink-2)]">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function HeroTile({
  label,
  value,
  delta,
  caption,
  icon,
  className = "",
}: {
  label: string;
  value: string;
  delta?: string;
  caption?: string;
  icon?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`flex flex-col justify-between rounded-[20px] p-5 text-white shadow-[var(--shadow-card)] ${className}`}
      style={{ background: "var(--accent-grad)" }}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-[13px] font-semibold opacity-95">{label}</span>
        {icon && (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/20 text-white">
            {icon}
          </span>
        )}
      </div>
      <div className="hero-number mt-3">{value}</div>
      {(delta || caption) && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px]">
          {delta && (
            <span className="rounded-full bg-white/20 px-2.5 py-0.5 font-semibold">{delta}</span>
          )}
          {caption && <span className="opacity-85">{caption}</span>}
        </div>
      )}
    </div>
  );
}

export function StatTile({
  label,
  value,
  delta,
  deltaTone = "neutral",
  caption,
  icon,
  emptyReason,
  className = "",
}: {
  label: string;
  value: string | null | undefined;
  delta?: string;
  deltaTone?: "good" | "bad" | "neutral";
  caption?: string;
  icon?: React.ReactNode;
  emptyReason?: string;
  className?: string;
}) {
  const toneClass =
    deltaTone === "good"
      ? "bg-[var(--teal-soft)] text-[var(--teal-ink)]"
      : deltaTone === "bad"
        ? "bg-[var(--crimson-soft)] text-[var(--crimson-ink)]"
        : "bg-[var(--card-muted)] text-[var(--ink-2)]";

  return (
    <div
      className={`flex flex-col justify-between rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-5 shadow-[var(--shadow-card)] ${className}`}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-[13px] font-semibold text-[var(--ink-2)]">{label}</span>
        {icon && (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--card-muted)] text-[var(--ink)]">
            {icon}
          </span>
        )}
      </div>
      <div className="hero-number mt-3 text-[var(--ink)]">{value ?? "—"}</div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px]">
        {value == null ? (
          <span className="text-[var(--ink-3)]">{emptyReason || "No run yet"}</span>
        ) : (
          <>
            {delta && <span className={`rounded-full px-2.5 py-0.5 font-semibold ${toneClass}`}>{delta}</span>}
            {caption && <span className="text-[var(--ink-3)]">{caption}</span>}
          </>
        )}
      </div>
    </div>
  );
}
