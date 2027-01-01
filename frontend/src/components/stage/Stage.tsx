import { Maximize2, Play, Radar, ZoomIn, ZoomOut } from "lucide-react";
import React, { useState } from "react";
import { Link } from "react-router-dom";
import { BankChip, ScoreBar } from "../ui/Badges";
import { NetworkCanvas, StageEdge, StageNode } from "./NetworkCanvas";

export function Stage({
  nodes,
  edges,
  heightClass = "h-[420px]",
  emptyMessage = "Waiting for the replay to start",
  selectedRingId,
  enablePlayHops = false,
  topLeftSlot,
  topRightSlot,
  bottomSlot,
  onSelectNode,
  onFpsSample,
}: {
  nodes: StageNode[];
  edges: StageEdge[];
  heightClass?: string;
  emptyMessage?: string;
  selectedRingId?: string | null;
  enablePlayHops?: boolean;
  topLeftSlot?: React.ReactNode;
  topRightSlot?: React.ReactNode;
  bottomSlot?: React.ReactNode;
  onSelectNode?: (node: StageNode) => void;
  onFpsSample?: (fps: number) => void;
}) {
  const [layoutMode, setLayoutMode] = useState<"clustered" | "force">("clustered");
  const [hiddenBanks, setHiddenBanks] = useState<Set<string>>(new Set());
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [hoverInfo, setHoverInfo] = useState<{ node: StageNode; x: number; y: number } | null>(null);
  const [hopIndex, setHopIndex] = useState<number | null>(null);

  const banks = Array.from(new Set(nodes.map((n) => n.bank))).sort();

  const toggleBank = (b: string) => {
    setHiddenBanks((prev) => {
      const next = new Set(prev);
      if (next.has(b)) next.delete(b);
      else next.add(b);
      return next;
    });
  };

  const playHops = () => {
    if (edges.length === 0) return;
    let i = 0;
    setHopIndex(0);
    const timer = window.setInterval(() => {
      i += 1;
      if (i >= edges.length) {
        window.clearInterval(timer);
        setHopIndex(null);
      } else {
        setHopIndex(i);
      }
    }, 650);
  };

  return (
    <div
      className={`stage-grid relative overflow-hidden rounded-[20px] border border-[var(--stage-line)] text-[var(--stage-ink)] ${heightClass}`}
    >
      {nodes.length === 0 ? (
        <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
          <div className="relative flex h-16 w-16 items-center justify-center rounded-full border border-[var(--stage-line)] bg-[var(--stage-surface)]">
            <Radar className="h-7 w-7 animate-spin text-[var(--accent)]" />
          </div>
          <p className="text-[14px] font-medium text-[var(--stage-ink-2)]">{emptyMessage}</p>
        </div>
      ) : (
        <NetworkCanvas
          nodes={nodes}
          edges={edges}
          layoutMode={layoutMode}
          hiddenBanks={hiddenBanks}
          flaggedOnly={flaggedOnly}
          selectedRingId={selectedRingId}
          activeHopIndex={hopIndex}
          zoom={zoom}
          pan={pan}
          onPanChange={setPan}
          onSelectNode={onSelectNode}
          onFpsSample={onFpsSample}
          onHoverNode={(node, pos) => {
            if (node && pos) setHoverInfo({ node, x: pos.x, y: pos.y });
            else setHoverInfo(null);
          }}
        />
      )}

      {topLeftSlot && <div className="absolute left-4 top-4 z-10">{topLeftSlot}</div>}
      {topRightSlot && <div className="absolute right-4 top-4 z-10">{topRightSlot}</div>}

      {/* Glass Controls (bottom-left) */}
      {nodes.length > 0 && (
        <div className="absolute bottom-4 left-4 z-10 flex flex-wrap items-center gap-2 rounded-2xl border border-[var(--stage-line)] bg-[var(--stage-surface)] px-3 py-2 text-[12px] backdrop-blur-md shadow-[var(--shadow-float)]">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(2.5, z + 0.25))}
            aria-label="Zoom in"
            className="rounded-lg p-1 text-[var(--stage-ink)] hover:bg-white/10"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.4, z - 0.25))}
            aria-label="Zoom out"
            className="rounded-lg p-1 text-[var(--stage-ink)] hover:bg-white/10"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              setZoom(1);
              setPan({ x: 0, y: 0 });
            }}
            aria-label="Fit view"
            className="rounded-lg p-1 text-[var(--stage-ink)] hover:bg-white/10"
          >
            <Maximize2 className="h-4 w-4" />
          </button>

          <span className="h-4 w-px bg-white/15" />

          <button
            type="button"
            onClick={() => setLayoutMode((m) => (m === "clustered" ? "force" : "clustered"))}
            className="rounded-full border border-white/15 px-2.5 py-0.5 font-medium text-[var(--stage-ink)] hover:bg-white/10"
          >
            {layoutMode === "clustered" ? "Clustered" : "Force"}
          </button>

          <button
            type="button"
            onClick={() => setFlaggedOnly((v) => !v)}
            className={`rounded-full px-2.5 py-0.5 font-medium ${
              flaggedOnly ? "bg-[var(--crimson)] text-white" : "border border-white/15 text-[var(--stage-ink-2)]"
            }`}
          >
            Flagged only
          </button>

          {enablePlayHops && (
            <button
              type="button"
              onClick={playHops}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--accent-btn)] px-2.5 py-0.5 font-semibold text-white"
            >
              <Play className="h-3 w-3" /> Play hops
            </button>
          )}

          {banks.length > 0 && (
            <div className="flex flex-wrap items-center gap-1 pl-1">
              {banks.map((b) => {
                const hidden = hiddenBanks.has(b);
                return (
                  <button
                    key={b}
                    type="button"
                    onClick={() => toggleBank(b)}
                    className={`rounded-full px-2 py-0.5 font-mono text-[12px] transition ${
                      hidden ? "opacity-35" : "bg-white/10"
                    }`}
                  >
                    {b}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {bottomSlot && <div className="absolute bottom-4 right-4 z-10">{bottomSlot}</div>}

      {/* Hover Card */}
      {hoverInfo && (
        <div
          className="pointer-events-none absolute z-20 w-60 rounded-2xl border border-[var(--line)] bg-[var(--card)] p-3 text-[12px] text-[var(--ink)] shadow-[var(--shadow-float)]"
          style={{
            left: Math.min(hoverInfo.x + 14, 340),
            top: Math.max(hoverInfo.y - 20, 12),
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono font-semibold">{hoverInfo.node.id.slice(0, 10)}</span>
            <BankChip bankId={hoverInfo.node.bank} />
          </div>
          <div className="mt-2">
            <ScoreBar score={hoverInfo.node.score} />
          </div>
          {hoverInfo.node.reason && (
            <div className="mt-1.5 text-[12px] text-[var(--ink-2)]">{hoverInfo.node.reason}</div>
          )}
          {hoverInfo.node.ringId && (
            <Link
              to={`/rings/${hoverInfo.node.ringId}`}
              className="mt-2 inline-block font-semibold text-[var(--accent-ink)]"
            >
              Open case →
            </Link>
          )}
        </div>
      )}
    </div>
  );
}
