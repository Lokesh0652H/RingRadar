import { useEffect, useRef } from "react";

export interface StageNode {
  id: string;
  bank: string;
  score: number;
  flagged: boolean;
  reason?: string;
  ringId?: string;
}

export interface StageEdge {
  id: string;
  source: string;
  target: string;
  srcBank: string;
  dstBank: string;
  amount: number;
  timestampSec?: number;
}

interface PositionedNode extends StageNode {
  x: number;
  y: number;
  r: number;
}

function resolveVarColor(varName: string): string {
  if (typeof window === "undefined") return "rgb(148,163,184)";
  const val = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
  return val || "rgb(148,163,184)";
}

function hashUnit(str: string, salt: number): number {
  let h = 2166136261 ^ salt;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 10000) / 10000;
}

export function NetworkCanvas({
  nodes,
  edges,
  layoutMode = "clustered",
  hiddenBanks,
  flaggedOnly = false,
  selectedRingId,
  activeHopIndex,
  zoom = 1,
  pan = { x: 0, y: 0 },
  onPanChange,
  onHoverNode,
  onSelectNode,
  onFpsSample,
}: {
  nodes: StageNode[];
  edges: StageEdge[];
  layoutMode?: "clustered" | "force";
  hiddenBanks?: Set<string>;
  flaggedOnly?: boolean;
  selectedRingId?: string | null;
  activeHopIndex?: number | null;
  zoom?: number;
  pan?: { x: number; y: number };
  onPanChange?: (p: { x: number; y: number }) => void;
  onHoverNode?: (node: StageNode | null, screenPos?: { x: number; y: number }) => void;
  onSelectNode?: (node: StageNode) => void;
  onFpsSample?: (fps: number) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const draggingRef = useRef<{ x: number; y: number; origX: number; origY: number } | null>(null);
  const positionedRef = useRef<PositionedNode[]>([]);
  const hoveredIdRef = useRef<string | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const colors: Record<string, string> = {
      bank_0: resolveVarColor("--bank-0"),
      bank_1: resolveVarColor("--bank-1"),
      bank_2: resolveVarColor("--bank-2"),
      bank_3: resolveVarColor("--bank-3"),
      bank_4: resolveVarColor("--bank-4"),
      bank_5: resolveVarColor("--bank-5"),
      accent: resolveVarColor("--accent"),
      crimson: resolveVarColor("--crimson"),
      ink: resolveVarColor("--stage-ink"),
      ink2: resolveVarColor("--stage-ink-2"),
    };

    const visibleNodes = nodes.filter(
      (n) => !(hiddenBanks?.has(n.bank) ?? false) && (!flaggedOnly || n.flagged)
    );
    const visibleSet = new Set(visibleNodes.map((n) => n.id));
    const visibleEdges = edges.filter((e) => visibleSet.has(e.source) && visibleSet.has(e.target));

    const banks = Array.from(new Set(visibleNodes.map((n) => n.bank))).sort();
    const bankCenters: Record<string, { x: number; y: number }> = {};
    const radius = 210;
    banks.forEach((b, i) => {
      const angle = (i / Math.max(banks.length, 1)) * Math.PI * 2 - Math.PI / 2;
      bankCenters[b] = {
        x: Math.cos(angle) * radius,
        y: Math.sin(angle) * radius,
      };
    });

    const posMap = new Map<string, PositionedNode>();
    const positioned: PositionedNode[] = visibleNodes.map((n) => {
      const center = layoutMode === "clustered" ? (bankCenters[n.bank] ?? { x: 0, y: 0 }) : { x: 0, y: 0 };
      const spread = layoutMode === "clustered" ? 130 : 320;
      const a = hashUnit(n.id, 1) * Math.PI * 2;
      const dist = Math.sqrt(hashUnit(n.id, 2)) * spread;
      const x = center.x + Math.cos(a) * dist;
      const y = center.y + Math.sin(a) * dist;
      const r = 6 + Math.min(Math.max(n.score, 0), 1) * 14;
      const pn: PositionedNode = { ...n, x, y, r };
      posMap.set(n.id, pn);
      return pn;
    });
    positionedRef.current = positioned;

    const particleEdges = visibleEdges.slice(0, 80);
    const flaggedNodes = positioned.filter((n) => n.flagged);

    // Pre-render static territory blobs, 5,000 edges, and unflagged nodes onto an offscreen canvas
    const offscreen = document.createElement("canvas");
    let cachedW = 0;
    let cachedH = 0;

    const renderStaticLayer = (w: number, h: number, dpr: number) => {
      offscreen.width = Math.floor(w * dpr);
      offscreen.height = Math.floor(h * dpr);
      const octx = offscreen.getContext("2d");
      if (!octx) return;

      const autoFit = Math.min(w, h) / 760;
      const effZoom = zoom * Math.min(Math.max(autoFit, 0.55), 1.25);

      octx.save();
      octx.scale(dpr, dpr);
      octx.translate(w / 2 + pan.x, h / 2 + pan.y);
      octx.scale(effZoom, effZoom);

      if (layoutMode === "clustered") {
        for (const b of banks) {
          const c = bankCenters[b];
          const bCol = colors[b] || colors.ink2;
          octx.globalAlpha = 0.08;
          octx.fillStyle = bCol;
          octx.beginPath();
          octx.arc(c.x, c.y, 150, 0, Math.PI * 2);
          octx.fill();
          octx.globalAlpha = 0.7;
          octx.font = "600 12px var(--font-mono)";
          octx.textAlign = "center";
          octx.fillText(b, c.x, c.y - 130);
        }
      }

      // Batch edges by bank color for fast rendering even at 5,000+ edges
      const useGradient = visibleEdges.length <= 500;
      if (useGradient) {
        for (let i = 0; i < visibleEdges.length; i++) {
          const e = visibleEdges[i];
          const s = posMap.get(e.source);
          const t = posMap.get(e.target);
          if (!s || !t) continue;
          const isHopActive = activeHopIndex != null && i === activeHopIndex;
          const isRingEdge =
            !selectedRingId || (s.ringId === selectedRingId && t.ringId === selectedRingId);
          octx.globalAlpha = isHopActive ? 0.95 : isRingEdge ? 0.45 : 0.08;
          octx.lineWidth = isHopActive ? 3.5 : e.srcBank !== e.dstBank ? 1.8 : 0.9;
          if (isHopActive) {
            octx.strokeStyle = colors.accent;
          } else if (e.srcBank !== e.dstBank) {
            const grad = octx.createLinearGradient(s.x, s.y, t.x, t.y);
            grad.addColorStop(0, colors[e.srcBank] || colors.ink2);
            grad.addColorStop(1, colors[e.dstBank] || colors.ink2);
            octx.strokeStyle = grad;
          } else {
            octx.strokeStyle = colors[e.srcBank] || colors.ink2;
          }
          const mx = (s.x + t.x) / 2 + (t.y - s.y) * 0.08;
          const my = (s.y + t.y) / 2 - (t.x - s.x) * 0.08;
          octx.beginPath();
          octx.moveTo(s.x, s.y);
          octx.quadraticCurveTo(mx, my, t.x, t.y);
          octx.stroke();
        }
      } else {
        const edgesByBank: Record<string, StageEdge[]> = {};
        for (const e of visibleEdges) {
          (edgesByBank[e.srcBank] ||= []).push(e);
        }
        octx.globalAlpha = 0.25;
        octx.lineWidth = 1;
        for (const [b, list] of Object.entries(edgesByBank)) {
          octx.strokeStyle = colors[b] || colors.ink2;
          octx.beginPath();
          for (const e of list) {
            const s = posMap.get(e.source);
            const t = posMap.get(e.target);
            if (!s || !t) continue;
            octx.moveTo(s.x, s.y);
            octx.lineTo(t.x, t.y);
          }
          octx.stroke();
        }
      }

      // Draw static nodes
      for (const n of positioned) {
        const dimmed = selectedRingId && n.ringId !== selectedRingId;
        octx.globalAlpha = dimmed ? 0.18 : n.flagged ? 1 : 0.5;
        octx.fillStyle = n.flagged ? colors.crimson : colors[n.bank] || colors.ink2;
        octx.beginPath();
        octx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        octx.fill();
        if (n.flagged) {
          octx.globalAlpha = 0.9;
          octx.font = "500 12px var(--font-mono)";
          octx.fillStyle = colors.ink;
          octx.textAlign = "center";
          const shortLbl = n.id.length > 10 ? `${n.id.slice(0, 4)}…${n.id.slice(-3)}` : n.id;
          octx.fillText(shortLbl, n.x, n.y - n.r - 6);
        }
      }
      octx.restore();
    };

    let rafId = 0;
    let frames = 0;
    let lastFpsTs = performance.now();

    const draw = (now: number) => {
      frames += 1;
      if (now - lastFpsTs >= 500) {
        const fps = (frames * 1000) / (now - lastFpsTs);
        onFpsSample?.(fps);
        frames = 0;
        lastFpsTs = now;
      }

      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
      }
      if (cachedW !== w || cachedH !== h) {
        cachedW = w;
        cachedH = h;
        renderStaticLayer(w, h, dpr);
      }

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (offscreen.width === 0 || offscreen.height === 0) {
        rafId = requestAnimationFrame(draw);
        return;
      }
      ctx.drawImage(offscreen, 0, 0);

      const autoFit = Math.min(w, h) / 760;
      const effZoom = zoom * Math.min(Math.max(autoFit, 0.55), 1.25);

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.translate(w / 2 + pan.x, h / 2 + pan.y);
      ctx.scale(effZoom, effZoom);

      // Animated money particles (capped at 80)
      const tPhase = (now / 1600) % 1;
      for (let i = 0; i < particleEdges.length; i++) {
        const e = particleEdges[i];
        const s = posMap.get(e.source);
        const t = posMap.get(e.target);
        if (!s || !t) continue;
        const p = (tPhase + (i * 0.13) % 1) % 1;
        const px = s.x + (t.x - s.x) * p;
        const py = s.y + (t.y - s.y) * p;
        ctx.fillStyle = e.srcBank !== e.dstBank ? colors.accent : colors.ink;
        ctx.globalAlpha = 0.9;
        ctx.beginPath();
        ctx.arc(px, py, 2.4, 0, Math.PI * 2);
        ctx.fill();
      }

      // Pulsing rings on flagged nodes only
      const pulse = 0.5 + 0.5 * Math.sin(now / 260);
      ctx.lineWidth = 2;
      for (const n of flaggedNodes) {
        const dimmed = selectedRingId && n.ringId !== selectedRingId;
        ctx.globalAlpha = dimmed ? 0.2 : 0.6;
        ctx.strokeStyle = selectedRingId === n.ringId ? colors.accent : colors.crimson;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r + 3 + pulse * 4, 0, Math.PI * 2);
        ctx.stroke();
      }

      ctx.restore();
      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  }, [nodes, edges, layoutMode, hiddenBanks, flaggedOnly, selectedRingId, activeHopIndex, zoom, pan, onFpsSample]);

  const hitTest = (clientX: number, clientY: number): PositionedNode | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const wx = (clientX - rect.left - rect.width / 2 - pan.x) / zoom;
    const wy = (clientY - rect.top - rect.height / 2 - pan.y) / zoom;
    for (let i = positionedRef.current.length - 1; i >= 0; i--) {
      const n = positionedRef.current[i];
      const dx = wx - n.x;
      const dy = wy - n.y;
      if (dx * dx + dy * dy <= (n.r + 4) * (n.r + 4)) return n;
    }
    return null;
  };

  return (
    <canvas
      ref={canvasRef}
      className="h-full w-full cursor-grab active:cursor-grabbing"
      onMouseDown={(e) => {
        draggingRef.current = { x: e.clientX, y: e.clientY, origX: pan.x, origY: pan.y };
      }}
      onMouseMove={(e) => {
        if (draggingRef.current && onPanChange) {
          onPanChange({
            x: draggingRef.current.origX + (e.clientX - draggingRef.current.x),
            y: draggingRef.current.origY + (e.clientY - draggingRef.current.y),
          });
          return;
        }
        const hit = hitTest(e.clientX, e.clientY);
        hoveredIdRef.current = hit?.id ?? null;
        if (hit) {
          const rect = canvasRef.current?.getBoundingClientRect();
          onHoverNode?.(hit, {
            x: e.clientX - (rect?.left ?? 0),
            y: e.clientY - (rect?.top ?? 0),
          });
        } else {
          onHoverNode?.(null);
        }
      }}
      onMouseUp={(e) => {
        if (draggingRef.current) {
          const moved =
            Math.abs(e.clientX - draggingRef.current.x) + Math.abs(e.clientY - draggingRef.current.y);
          draggingRef.current = null;
          if (moved < 4) {
            const hit = hitTest(e.clientX, e.clientY);
            if (hit) onSelectNode?.(hit);
          }
        }
      }}
      onMouseLeave={() => {
        draggingRef.current = null;
        hoveredIdRef.current = null;
        onHoverNode?.(null);
      }}
    />
  );
}
