import React from "react";

export function renderHatchedDefs() {
  return (
    <defs>
      <pattern
        id="hatched-orange"
        width="8"
        height="8"
        patternTransform="rotate(45 0 0)"
        patternUnits="userSpaceOnUse"
      >
        <rect width="8" height="8" style={{ fill: "var(--accent-soft)" }} />
        <line x1="0" y1="0" x2="0" y2="8" style={{ stroke: "var(--accent)", strokeWidth: 4 }} />
      </pattern>
      <pattern
        id="hatched-crimson"
        width="8"
        height="8"
        patternTransform="rotate(45 0 0)"
        patternUnits="userSpaceOnUse"
      >
        <rect width="8" height="8" style={{ fill: "var(--crimson-soft)" }} />
        <line x1="0" y1="0" x2="0" y2="8" style={{ stroke: "var(--crimson)", strokeWidth: 4 }} />
      </pattern>
      <linearGradient id="area-accent" x1="0" y1="0" x2="0" y2="1">
        <stop offset="5%" style={{ stopColor: "var(--accent)", stopOpacity: 0.28 }} />
        <stop offset="95%" style={{ stopColor: "var(--accent)", stopOpacity: 0 }} />
      </linearGradient>
      <linearGradient id="area-teal" x1="0" y1="0" x2="0" y2="1">
        <stop offset="5%" style={{ stopColor: "var(--teal)", stopOpacity: 0.28 }} />
        <stop offset="95%" style={{ stopColor: "var(--teal)", stopOpacity: 0 }} />
      </linearGradient>
    </defs>
  );
}

export const CHART_GRID_PROPS = {
  stroke: "var(--line)",
  vertical: false,
};

export const CHART_AXIS_PROPS = {
  stroke: "var(--ink-3)",
  tickLine: false,
  axisLine: false,
  fontSize: 12,
  fontFamily: "var(--font-mono)",
};

export function ChartTooltipCard({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ name?: string; value?: number | string; color?: string }>;
  label?: string | number;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--card)] p-3 text-[12px] shadow-[var(--shadow-float)]">
      {label !== undefined && (
        <div className="mb-1.5 font-mono font-semibold text-[var(--ink)]">{String(label)}</div>
      )}
      <div className="space-y-1">
        {payload.map((entry, idx) => (
          <div key={idx} className="flex items-center justify-between gap-4">
            <span className="text-[var(--ink-2)]">{entry.name}</span>
            <span className="font-mono font-semibold tabular-nums text-[var(--ink)]">
              {typeof entry.value === "number" ? entry.value.toFixed(4) : String(entry.value)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export const CHART_TOOLTIP_WRAPPER: React.CSSProperties = {
  outline: "none",
};
