import { useTheme } from "../hooks/useTheme";

const BANK_TOKENS = [
  { id: "bank_0", varName: "--bank-0" },
  { id: "bank_1", varName: "--bank-1" },
  { id: "bank_2", varName: "--bank-2" },
  { id: "bank_3", varName: "--bank-3" },
  { id: "bank_4", varName: "--bank-4" },
  { id: "bank_5", varName: "--bank-5" },
];

export function DesignSystemPage() {
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="page-title">RingRadar Design System</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Single-source tokens, typography, bank identity colours, and the dark Stage surface.
          </p>
        </div>
        <button
          type="button"
          onClick={toggleTheme}
          className="rounded-full bg-[var(--action-bg)] px-4 py-2 text-[14px] font-semibold text-[var(--action-ink)] transition active:scale-98"
        >
          Active theme: {theme} (switch)
        </button>
      </div>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-12">
        {/* Brand Hero Tile */}
        <div
          className="md:col-span-4 rounded-[20px] p-6 text-white shadow-[var(--shadow-card)]"
          style={{ background: "var(--accent-grad)" }}
        >
          <div className="text-[13px] font-medium opacity-90">Hero Accent Tile</div>
          <div className="hero-number mt-3">0.0435</div>
          <div className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-white/20 px-2.5 py-0.5 text-[12px] font-semibold">
            +31.4% vs Single-bank
          </div>
        </div>

        {/* Surfaces & Ink */}
        <div className="md:col-span-8 rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-6 shadow-[var(--shadow-card)]">
          <h2 className="text-[15px] font-bold text-[var(--ink)]">Surfaces & Semantic Tokens</h2>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-[var(--line)] bg-[var(--canvas)] p-3">
              <div className="text-[12px] font-semibold text-[var(--ink)]">--canvas</div>
              <div className="text-[12px] text-[var(--ink-2)]">Backdrop</div>
            </div>
            <div className="rounded-xl border border-[var(--line)] bg-[var(--shell)] p-3">
              <div className="text-[12px] font-semibold text-[var(--ink)]">--shell</div>
              <div className="text-[12px] text-[var(--ink-2)]">App shell</div>
            </div>
            <div className="rounded-xl border border-[var(--line)] bg-[var(--card-muted)] p-3">
              <div className="text-[12px] font-semibold text-[var(--ink)]">--card-muted</div>
              <div className="text-[12px] text-[var(--ink-2)]">Sub-surface</div>
            </div>
            <div className="rounded-xl border border-[var(--line)] bg-[var(--stage-bg)] p-3">
              <div className="text-[12px] font-semibold text-[var(--stage-ink)]">--stage-bg</div>
              <div className="text-[12px] text-[var(--stage-ink-2)]">Always dark</div>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--crimson-soft)] px-3 py-1 text-[12px] font-semibold text-[var(--crimson)]">
              <span className="h-2 w-2 rounded-full bg-[var(--crimson)]" /> Threat / Flagged
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--teal-soft)] px-3 py-1 text-[12px] font-semibold text-[var(--teal)]">
              <span className="h-2 w-2 rounded-full bg-[var(--teal)]" /> Safe / Federated
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--warning-soft)] px-3 py-1 text-[12px] font-semibold text-[var(--warning)]">
              <span className="h-2 w-2 rounded-full bg-[var(--warning)]" /> Pending Advisory
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-soft)] px-3 py-1 text-[12px] font-semibold text-[var(--accent-ink)]">
              <span className="h-2 w-2 rounded-full bg-[var(--accent)]" /> Brand Accent
            </span>
          </div>
        </div>

        {/* Bank Identity Colours */}
        <div className="md:col-span-6 rounded-[20px] border border-[var(--line)] bg-[var(--card)] p-6 shadow-[var(--shadow-card)]">
          <h2 className="text-[15px] font-bold text-[var(--ink)]">Bank Identity Palette</h2>
          <div className="mt-4 grid grid-cols-3 gap-3">
            {BANK_TOKENS.map((b) => (
              <div
                key={b.id}
                className="flex items-center gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--card-muted)] px-3 py-2"
              >
                <span className="h-3 w-3 rounded-full" style={{ backgroundColor: `var(${b.varName})` }} />
                <span className="font-mono text-[13px] text-[var(--ink)]">{b.id}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Dark Stage Preview */}
        <div className="md:col-span-6 stage-grid rounded-[20px] border border-[var(--stage-line)] p-6 text-[var(--stage-ink)]">
          <div className="text-[13px] font-semibold text-[var(--stage-ink-2)]">Dark Stage Surface</div>
          <div className="mt-2 text-[20px] font-bold">Cross-Bank Graph Canvas</div>
          <p className="mt-1 text-[13px] text-[var(--stage-ink-2)]">
            Always dark (var(--stage-bg)) in both light and dark themes so bank territories and crimson alerts stand out.
          </p>
        </div>
      </div>
    </div>
  );
}
