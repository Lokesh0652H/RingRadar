import { Activity, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  CHART_AXIS_PROPS,
  CHART_GRID_PROPS,
  CHART_TOOLTIP_WRAPPER,
  ChartTooltipCard,
  renderHatchedDefs,
} from "../components/charts/ChartTheme";
import {
  BankChip,
  CopyableToken,
  HealthDot,
  ProgressBar,
  ScoreBar,
  StatusPill,
} from "../components/ui/Badges";
import { Button, SegmentedControl } from "../components/ui/Button";
import { Card, HeroTile, StatTile } from "../components/ui/Card";
import {
  EmptyState,
  ErrorState,
  Modal,
  Select,
  Skeleton,
  Slider,
  Stepper,
  Tabs,
  Toggle,
} from "../components/ui/Controls";
import { ColumnDef, DataTable } from "../components/ui/DataTable";
import { Stage } from "../components/stage/Stage";
import { StageEdge, StageNode } from "../components/stage/NetworkCanvas";
import { useTheme } from "../hooks/useTheme";

interface DemoRow {
  id: string;
  bank: string;
  score: number;
  status: "ok" | "pending" | "danger";
}

const SAMPLE_ROWS: DemoRow[] = [
  { id: "tok_7f3a91c210", bank: "bank_0", score: 0.842, status: "danger" },
  { id: "tok_2c9104b811", bank: "bank_1", score: 0.615, status: "pending" },
  { id: "tok_9b1023e402", bank: "bank_2", score: 0.148, status: "ok" },
];

const CHART_DEMO = [
  { metric: "AUC-ROC", baseline: 0.72, federated: 0.75 },
  { metric: "PR-AUC", baseline: 0.033, federated: 0.044 },
  { metric: "P@R10", baseline: 0.078, federated: 0.102 },
];

export function DesignSystemPage() {
  const { theme, toggleTheme } = useTheme();
  const [seg, setSeg] = useState<"all" | "flagged">("all");
  const [tab, setTab] = useState<"overview" | "states" | "stage">("overview");
  const [sliderVal, setSliderVal] = useState(0.5);
  const [toggleVal, setToggleVal] = useState(true);
  const [selBank, setSelBank] = useState("bank_0");
  const [modalOpen, setModalOpen] = useState(false);
  const [perfNodes, setPerfNodes] = useState<StageNode[]>([]);
  const [perfEdges, setPerfEdges] = useState<StageEdge[]>([]);
  const [fps, setFps] = useState<number>(0);

  const launchPerfGraph = () => {
    const banks = ["bank_0", "bank_1", "bank_2", "bank_3"];
    const nList: StageNode[] = Array.from({ length: 1000 }, (_, i) => ({
      id: `perf_${i}`,
      bank: banks[i % 4],
      score: i % 25 === 0 ? 0.85 : 0.2,
      flagged: i % 25 === 0,
      ringId: i % 25 === 0 ? "ring_perf" : undefined,
    }));
    const eList: StageEdge[] = Array.from({ length: 5000 }, (_, i) => {
      const s = i % 1000;
      const t = (i * 7 + 13) % 1000;
      return {
        id: `pe_${i}`,
        source: `perf_${s}`,
        target: `perf_${t}`,
        srcBank: banks[s % 4],
        dstBank: banks[t % 4],
        amount: 500 + (i % 1000),
      };
    });
    setPerfNodes(nList);
    setPerfEdges(eList);
  };

  const cols: Array<ColumnDef<DemoRow>> = [
    { key: "id", header: "Token", render: (r) => <CopyableToken token={r.id} /> },
    { key: "bank", header: "Bank", render: (r) => <BankChip bankId={r.bank} /> },
    { key: "score", header: "Risk Score", align: "right", render: (r) => <ScoreBar score={r.score} /> },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusPill
          label={r.status === "danger" ? "Flagged" : r.status === "pending" ? "Pending" : "Clean"}
          tone={r.status}
        />
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="page-title">RingRadar Design System</h1>
          <p className="mt-1 text-[15px] text-[var(--ink-2)]">
            Shared UI primitives, chart theme, and states in light and dark modes.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" onClick={() => setModalOpen(true)}>
            Open Modal
          </Button>
          <Button variant="primary" onClick={toggleTheme}>
            Theme: {theme}
          </Button>
        </div>
      </div>

      <Tabs
        tabs={[
          { value: "overview", label: "Components & Chart" },
          { value: "states", label: "Loading, Empty & Error States" },
          { value: "stage", label: "Stage & 1k/5k Perf" },
        ]}
        value={tab}
        onChange={setTab}
      />

      {tab === "overview" ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-12">
          <HeroTile
            className="md:col-span-4"
            label="Hero Accent Tile"
            value="0.0435"
            delta="+31.4% vs Local"
            caption="Component preview"
            icon={<Zap className="h-4 w-4" />}
          />
          <StatTile
            className="md:col-span-4"
            label="Stat Tile (Populated)"
            value="25.9 ms"
            delta="p95 < 1000 ms"
            deltaTone="good"
            caption="this period"
            icon={<Activity className="h-4 w-4" />}
          />
          <StatTile
            className="md:col-span-4"
            label="Stat Tile (Empty)"
            value={null}
            emptyReason="No training run yet"
            icon={<ShieldAlert className="h-4 w-4" />}
          />

          <Card className="md:col-span-6" title="Buttons, Pills & Controls" subtitle="Interactive states">
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Button variant="primary">Primary</Button>
                <Button variant="accent">Accent</Button>
                <Button variant="secondary">Secondary</Button>
                <Button variant="ghost">Ghost</Button>
                <Button variant="danger">Danger</Button>
                <Button variant="primary" loading>
                  Loading
                </Button>
                <Button variant="secondary" disabled>
                  Disabled
                </Button>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <SegmentedControl
                  options={[
                    { value: "all", label: "All" },
                    { value: "flagged", label: "Flagged" },
                  ]}
                  value={seg}
                  onChange={setSeg}
                />
                <HealthDot ok label="Coordinator" />
                <HealthDot ok={false} label="Offline" />
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Select
                  label="Bank"
                  value={selBank}
                  onChange={setSelBank}
                  options={[
                    { value: "bank_0", label: "bank_0" },
                    { value: "bank_1", label: "bank_1" },
                  ]}
                />
                <Slider label="Threshold" value={sliderVal} min={0.1} max={0.9} step={0.05} onChange={setSliderVal} />
                <div className="flex items-end pb-2">
                  <Toggle label="DP Enabled" checked={toggleVal} onChange={setToggleVal} />
                </div>
              </div>
              <ProgressBar value={68} label="Pipeline progress (68%)" />
            </div>
          </Card>

          <Card className="md:col-span-6" title="Hatched vs Solid Chart Theme" subtitle="Shared Recharts styling" live>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={CHART_DEMO}>
                  {renderHatchedDefs()}
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="metric" {...CHART_AXIS_PROPS} />
                  <YAxis {...CHART_AXIS_PROPS} />
                  <Tooltip content={<ChartTooltipCard />} wrapperStyle={CHART_TOOLTIP_WRAPPER} />
                  <Bar dataKey="baseline" name="Single-bank" fill="var(--ink)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="federated" name="Federated BEE" fill="url(#hatched-orange)" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="md:col-span-8" title="DataTable Component" subtitle="Searchable, right-aligned mono numerals">
            <DataTable
              data={SAMPLE_ROWS}
              columns={cols}
              rowKey={(r) => r.id}
              searchable
              searchFilter={(r, q) => r.id.toLowerCase().includes(q) || r.bank.toLowerCase().includes(q)}
              selectable
            />
          </Card>

          <Card className="md:col-span-4" title="Stepper & Stage">
            <Stepper
              steps={[
                { label: "Data acquired", detail: "HI-Small verified", done: true },
                { label: "Federated BEE", detail: "In progress", done: false, active: true },
                { label: "Live detection", detail: "Pending", done: false },
              ]}
            />
          </Card>
        </div>
      ) : tab === "states" ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          <Card title="Skeleton State">
            <div className="space-y-3">
              <Skeleton className="h-8 w-2/3" />
              <Skeleton className="h-24 w-full" />
            </div>
          </Card>
          <Card title="Empty State">
            <EmptyState
              icon={<ShieldCheck className="h-7 w-7" />}
              message="No training run yet. Launch a federated run to see metrics."
              action={<Button size="sm">Go to Training Lab</Button>}
            />
          </Card>
          <Card title="Error State">
            <ErrorState error={new Error("Coordinator unreachable on port 8001")} onRetry={() => {}} />
          </Card>
        </div>
      ) : (
        <Card
          title="Dark Stage Stress Test"
          subtitle="Renders 1,000 nodes and 5,000 edges with bank territories and live particles"
          action={
            <div className="flex items-center gap-3">
              {fps > 0 && (
                <span className="font-mono text-[13px] font-semibold text-[var(--teal)]" data-testid="stage-fps">
                  {fps.toFixed(1)} FPS
                </span>
              )}
              <Button size="sm" onClick={launchPerfGraph}>
                Render 1k / 5k Graph
              </Button>
            </div>
          }
        >
          <Stage
            nodes={perfNodes}
            edges={perfEdges}
            heightClass="h-[460px]"
            enablePlayHops
            onFpsSample={setFps}
          />
        </Card>
      )}

      <Modal open={modalOpen} title="Component Modal Preview" onClose={() => setModalOpen(false)}>
        <p className="text-[14px] text-[var(--ink-2)]">
          Modals use a 24px rounded surface with soft backdrop blur and keyboard escape support.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setModalOpen(false)}>
            Close
          </Button>
          <Button variant="accent" onClick={() => setModalOpen(false)}>
            Confirm
          </Button>
        </div>
      </Modal>
    </div>
  );
}
