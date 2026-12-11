<script lang="ts">
  import BarRankChart, { type RankBarItem } from "../components/BarRankChart.svelte";
  import DistributionChart, { type DistributionMarker } from "../components/DistributionChart.svelte";
  import FanChart from "../components/FanChart.svelte";
  import CopilotRiskWorkingAnalysis from "../components/CopilotRiskWorkingAnalysis.svelte";
  import TimeSeriesChart, { type ChartPoint, type ChartSeries } from "../components/TimeSeriesChart.svelte";
  import { chartTimeFromTimestamp } from "../lib/chart-data";
  import {
    buildRiskWorkspaceModel,
    describeAnalysisWindow,
    type CandidateAllocationRow,
    type DrawdownEpisode,
    type ExposureBreakdownRow,
    type HoldingRiskRow,
    type ReturnFrequency,
    type RiskMode,
    type RiskKpi,
    type RiskContributionRow,
    type RiskCorrelationMatrixView,
    type RiskTableRow,
    type StressEpisodeRow,
    type StressLegRow,
  } from "../lib/risk-workspace";
  import {
    adoptRiskSourceFromResult,
    resolveRiskSourceView,
    riskSourceScopeFor,
    type RiskSourceId,
  } from "../lib/risk-source";
  import {
    strategyLabBenchmarkLabel,
    strategyLabBenchmarkPoints,
    strategyLabBookControls,
    strategyLabControlsToSeed,
    type StrategyLabBookControls,
  } from "../lib/risk-handoff";
  import type { CopilotWorkingAnalysis, IndexedValuePoint, PortfolioSnapshot, RiskDependencyNetwork, RiskFrontierPoint, RiskResult, RiskStressReplay, TimeSeriesPoint, WorkspaceMode } from "../lib/api/types";
  import type { RiskComputeOptions, StrategyLabResearchBook } from "../lib/stores/app";
  import { colorWithAlpha, mixToken } from "../lib/chart-colors";
  import AttachToIdea from "../components/AttachToIdea.svelte";
  import { riskAttachTarget } from "../lib/idea-attach";
  import { attachToIdea } from "../lib/stores/ideas";

  export let mode: WorkspaceMode | null = "portfolio";
  export let activeMode: RiskMode = "overview";
  export let snapshot: PortfolioSnapshot | null = null;
  export let researchSnapshot: PortfolioSnapshot | null = null;
  export let strategyLabResearchBook: StrategyLabResearchBook | null = null;
  export let result: RiskResult | null = null;
  export let workingAnalysis: CopilotWorkingAnalysis | null = null;
  export let loading = false;
  export let onCompute: (options: RiskComputeOptions) => Promise<void> | void;
  // Replay histórico: se pide al abrir Scenarios porque carga historia larga de cada posición.
  export let stressReplay: RiskStressReplay | null = null;
  export let stressReplayLoading = false;
  export let onLoadStressReplay: () => Promise<unknown> | void = () => {};

  let selectedEpisodeId: string | null = null;
  let stressRequestedFor: RiskResult | null = null;
  $: if (activeMode === "scenarios" && result && stressRequestedFor !== result) {
    stressRequestedFor = result;
    selectedEpisodeId = null;
    void onLoadStressReplay();
  }

  type ComputeMethod = "core" | "monteCarlo";
  type FrontierPlotPoint = {
    label: string;
    kind: string;
    annualReturn: number;
    annualVol: number;
    sharpe: number | null;
    historyRows: number | null;
    historyStart: string | null;
    historyEnd: string | null;
    sourceProvider: string | null;
    x: number;
    y: number;
    clipped: boolean;
  };

  type FrontierPlotModel = {
    points: FrontierPlotPoint[];
    frontierPath: string;
    xMin: number;
    xMax: number;
    yMin: number;
    yMax: number;
  };
  type DependencyPlotNode = RiskDependencyNetwork["nodes"][number] & { x: number; y: number; r: number };
  type DependencyDragState = {
    pointerId: number;
    startX: number;
    startY: number;
    panX: number;
    panY: number;
  };

  const modes: Array<{ id: RiskMode; label: string }> = [
    { id: "overview", label: "Overview" },
    { id: "exposures", label: "Exposures" },
    { id: "drawdowns", label: "Drawdowns" },
    { id: "correlation", label: "Correlation" },
    { id: "scenarios", label: "Scenarios" },
    { id: "optimization", label: "Optimization" },
  ];

  let benchmarkSymbol = "SPY";
  let confidence = 0.95;
  let lookbackDays = 252;
  let horizonDays = 1;
  let mcHorizonDays = 10;
  let mcSimulationModel = "Gaussian";
  let mcNumSimulations = 2000;
  let betaWindow = 126;
  let returnFrequency: ReturnFrequency = "daily";
  let selectedSource: RiskSourceId = "portfolio";
  let activeComputeMethod: ComputeMethod | null = null;
  let adoptedResult: RiskResult | null = null;
  // Libro de Strategy Lab cuyo benchmark y lookback ocupan ahora los controles.
  let seededBookKey: string | null = null;
  const STANDARD_LOOKBACKS = [126, 252, 504];

  let computeSnapshot: PortfolioSnapshot | null = snapshot;
  let renderSnapshot: PortfolioSnapshot | null = snapshot;
  let selectedSourceLabel = "Live account portfolio";
  let renderedSourceLabel = "Live account portfolio";
  let workspace = buildRiskWorkspaceModel(null, null, {
    sourceScope: "portfolio",
    benchmarkSymbol,
    returnFrequency,
  });
  let cumulativeChart: ChartSeries[] = [];
  let rollingVolChart: ChartSeries[] = [];
  let rollingBetaChart: ChartSeries[] = [];
  let drawdownChart: ChartSeries[] = [];
  let scenarioBars: RankBarItem[] = [];
  let riskContributionBars: RankBarItem[] = [];
  let weightBars: RankBarItem[] = [];
  let exposureBars: RankBarItem[] = [];
  let optimizationBars: RankBarItem[] = [];
  let realizedReturns: number[] = [];
  let realizedMarkers: DistributionMarker[] = [];
  let monteCarloMarkers: DistributionMarker[] = [];
  let fanHistory: IndexedValuePoint[] = [];
  let frontierPlot: FrontierPlotModel = buildFrontierPlot([]);
  let frontierW = 0;
  let frontierH = 0;
  let hoveredFrontierIdx: number | null = null;
  let dependencyW = 0;
  let dependencyH = 0;
  let hoveredDependencySymbol: string | null = null;
  let dependencyZoom = 1.28;
  let dependencyPanX = 0;
  let dependencyPanY = 0;
  let dependencyDrag: DependencyDragState | null = null;
  const FRONTIER_PAD = { l: 38, r: 14, t: 14, b: 28 };
  const DEPENDENCY_MIN_ZOOM = 0.62;
  const DEPENDENCY_MAX_ZOOM = 4.2;
  const DEPENDENCY_DEFAULT_ZOOM = 1.28;

  const fmt = (value: number | null | undefined, digits = 2) =>
    value == null || !Number.isFinite(value) ? "N/A" : value.toLocaleString("en-US", { maximumFractionDigits: digits });

  function corrColor(value: number | null | undefined) {
    if (value == null || !Number.isFinite(value)) return "transparent";
    const clamped = Math.max(-1, Math.min(1, value));
    if (clamped >= 0) {
      const a = 0.06 + clamped * clamped * 0.62;
      return mixToken("--negative-muted", Number(a.toFixed(3)));
    }
    const a = 0.06 + clamped * clamped * 0.45;
    return mixToken("--positive", Number(a.toFixed(3)));
  }

  function corrTextColor(value: number | null | undefined) {
    if (value == null || !Number.isFinite(value)) return "var(--text-2)";
    return Math.abs(value) > 0.55 ? "var(--text-0)" : "var(--text-1)";
  }

  /* Cluster identity colours: clusters are categories, so the categorical
     ramp (3:1 on the sheet in both themes). */
  const CLUSTER_COLORS = ["--cat-1", "--cat-3", "--cat-2", "--cat-4", "--cat-5", "--cat-6", "--cat-7", "--cat-8"];

  function clusterColor(clusterId: number, alpha = 1) {
    const color = CLUSTER_COLORS[Math.abs(clusterId) % CLUSTER_COLORS.length];
    return color.startsWith("--") ? mixToken(color, alpha) : colorWithAlpha(color, alpha);
  }

  const pct = (value: number | null | undefined, digits = 1) =>
    value == null || !Number.isFinite(value) ? "N/A" : `${(value * 100).toFixed(digits)}%`;

  const currency = (value: number | null | undefined, baseCurrency = workspace.context.baseCurrency) =>
    value == null || !Number.isFinite(value) ? "N/A" : `${baseCurrency} ${Math.round(value).toLocaleString("en-US")}`;

  const toneClass = (tone: string | undefined | null) => tone ?? "";
  const cellValue = (value: string | number | null) => value == null ? "N/A" : String(value);

  function riskSnapshotFor(
    id: RiskSourceId,
    accountSnapshot: PortfolioSnapshot | null,
    researchScopeSnapshot: PortfolioSnapshot | null,
    book: StrategyLabResearchBook | null
  ): PortfolioSnapshot | null {
    if (id === "strategy_lab_book") return book?.snapshot ?? null;
    if (id === "research") return researchScopeSnapshot;
    return accountSnapshot;
  }

  function riskSourceLabelFor(id: RiskSourceId, book: StrategyLabResearchBook | null) {
    if (id === "strategy_lab_book") return book?.sourceLabel ?? "Strategy Lab research book";
    if (id === "research") return "Research scope snapshot";
    return "Live account portfolio";
  }

  $: availableRiskSources = [
    ...(snapshot ? [{ id: "portfolio" as const, label: "Live Account Portfolio" }] : []),
    ...(researchSnapshot ? [{ id: "research" as const, label: "Research Scope Snapshot" }] : []),
    ...(strategyLabResearchBook ? [{ id: "strategy_lab_book" as const, label: strategyLabResearchBook.sourceLabel }] : [])
  ];
  $: if (!availableRiskSources.some((source) => source.id === selectedSource)) {
    selectedSource = strategyLabResearchBook
      ? "strategy_lab_book"
      : mode === "research" && researchSnapshot
        ? "research"
        : snapshot
          ? "portfolio"
          : availableRiskSources[0]?.id ?? "portfolio";
  }
  // A handoff computes from one source and switches tab without touching this
  // control, so adopt the source the arriving result was computed from. Without
  // this the selector keeps its own opinion and the screen mixes two books.
  $: if (result !== adoptedResult) {
    adoptedResult = result;
    const adopted = adoptRiskSourceFromResult({ selected: selectedSource, available: availableRiskSources, result });
    if (adopted) selectedSource = adopted;
  }
  // El benchmark y el lookback del libro se adoptan cuando cambia el libro, no
  // solo cuando cambia la fuente: con el libro ya seleccionado (segundo traspaso
  // o vista sin snapshot de cuenta) el siguiente recálculo usaría valores ajenos.
  $: if (selectedSource !== "strategy_lab_book") {
    seededBookKey = null;
  } else {
    const seed = strategyLabControlsToSeed({ selected: selectedSource, book: strategyLabResearchBook, seededKey: seededBookKey });
    // Asignaciones en línea para que las sentencias reactivas dependientes se ordenen después.
    if (seed) {
      benchmarkSymbol = seed.benchmarkSymbol;
      lookbackDays = seed.lookbackDays ?? lookbackDays;
      seededBookKey = seed.key;
    }
  }

  function adoptBookControls(controls: StrategyLabBookControls) {
    benchmarkSymbol = controls.benchmarkSymbol;
    lookbackDays = controls.lookbackDays ?? lookbackDays;
    seededBookKey = controls.key;
  }
  $: sourceView = resolveRiskSourceView({ selected: selectedSource, result });
  // I4c: un libro de investigación de Strategy Lab se adjunta a una idea como snapshot de riesgo.
  // GUA-20261202-21: el snapshot repite la ventana y el benchmark que la vista muestra. Si en pantalla hay un
  // resultado del libro, manda su ventana calculada; el control puede haber cambiado sin recalcular.
  $: shownBookLookback = sourceView.rendered === "strategy_lab_book" ? result?.metrics?.requested_lookback_days ?? null : null;
  $: riskAttach = riskAttachTarget(strategyLabResearchBook?.composition ?? null, attachToIdea, {
    lookbackDays: shownBookLookback ?? lookbackDays,
    benchmark: benchmarkSymbol,
  });
  $: computeSnapshot = riskSnapshotFor(selectedSource, snapshot, researchSnapshot, strategyLabResearchBook);
  $: renderSnapshot = riskSnapshotFor(sourceView.rendered, snapshot, researchSnapshot, strategyLabResearchBook);
  $: selectedSourceLabel = riskSourceLabelFor(selectedSource, strategyLabResearchBook);
  $: renderedSourceLabel = riskSourceLabelFor(sourceView.rendered, strategyLabResearchBook);
  $: benchmarkLabel = sourceView.rendered === "strategy_lab_book" && strategyLabResearchBook
    ? strategyLabBenchmarkLabel(strategyLabResearchBook, benchmarkSymbol)
    : benchmarkSymbol.trim().toUpperCase() || "SPY";
  $: workspace = buildRiskWorkspaceModel(renderSnapshot, result, {
    sourceScope: sourceView.renderScope,
    sourceLabel: renderedSourceLabel,
    benchmarkSymbol: benchmarkLabel,
    returnFrequency,
    stressReplay,
    stressReplayLoading,
    selectedEpisodeId,
  });

  $: headerKpis = (() => {
    const coverage: RiskKpi = {
      label: "Coverage",
      value: workspace.context.coverageLabel,
      tone: (result?.metrics.risk_coverage_ratio ?? 1) < 0.95 ? "warning" : undefined,
    } as RiskKpi;
    let modeKpis: RiskKpi[] = [];
    if (activeMode === "overview") modeKpis = workspace.overviewKpis;
    else if (activeMode === "exposures") modeKpis = workspace.exposureKpis;
    else if (activeMode === "drawdowns") modeKpis = workspace.drawdownKpis;
    else if (activeMode === "correlation") modeKpis = workspace.correlationKpis;
    else if (activeMode === "scenarios") modeKpis = workspace.scenarioKpis;
    else modeKpis = workspace.optimizationKpis;
    return [coverage, ...modeKpis.slice(0, 4)];
  })();

  $: correlationMatrix = workspace.correlationMatrix;
  $: stressCorrelation = (() => {
    const normal = result?.metrics.correlation ?? null;
    if (normal == null || !Number.isFinite(normal)) return { normal: null, stress: null, delta: null };
    const stress = Math.min(0.99, normal + 0.15);
    return { normal, stress, delta: stress - normal };
  })();

  async function submit(method: ComputeMethod, sourceId: RiskSourceId = selectedSource) {
    const book = sourceId === "strategy_lab_book" ? strategyLabResearchBook : null;
    activeComputeMethod = method;
    try {
      await onCompute({
        snapshot: riskSnapshotFor(sourceId, snapshot, researchSnapshot, strategyLabResearchBook),
        sourceScope: riskSourceScopeFor(sourceId),
        researchBookReturnPoints: book?.object.return_points ?? [],
        researchBookBenchmarkPoints: book ? strategyLabBenchmarkPoints(book, benchmarkSymbol) : null,
        researchBookRiskLegs: book?.object.risk_legs ?? [],
        riskSourceLabel: riskSourceLabelFor(sourceId, strategyLabResearchBook),
        riskSourceObjectId: book?.object.object_id ?? null,
        riskSourceOrigin: book ? String(book.object.provenance.origin ?? "strategy_lab") : null,
        alpha: confidence,
        lookbackDays,
        horizonDays,
        mcHorizonDays,
        mcSimulationModel,
        mcNumSimulations,
        betaWindow,
        benchmarkSymbol: benchmarkSymbol.trim().toUpperCase() || "SPY",
        includeMonteCarlo: method === "monteCarlo"
      });
    } finally {
      activeComputeMethod = null;
    }
  }

  // Selecting the book alone would leave the account-computed result on screen,
  // so the shortcut selects and recomputes as one action.
  function loadStrategyBook() {
    selectedSource = "strategy_lab_book";
    // La reactividad no corre antes de submit: se siembran ya los parámetros del libro.
    if (strategyLabResearchBook) adoptBookControls(strategyLabBookControls(strategyLabResearchBook));
    return submit("core", "strategy_lab_book");
  }

  function cumulativeSeries(points: TimeSeriesPoint[], id: string, label: string, color: string, lineStyle?: "solid" | "dashed"): ChartSeries | null {
    if (!points.length) return null;
    let cumulative = 1;
    return {
      id,
      label,
      color,
      type: "line",
      lineStyle,
      data: points.map((point) => {
        cumulative *= 1 + point.value;
        return { time: chartTimeFromTimestamp(point.timestamp), value: cumulative };
      }),
    };
  }

  function drawdownSeries(points: TimeSeriesPoint[]): ChartSeries[] {
    if (!points.length) return [];
    let cumulative = 1;
    let peak = 1;
    return [{
      id: "drawdown",
      label: "Drawdown",
      color: "var(--chart-negative)",
      type: "area",
      invertFilledArea: true,
      data: points.map((point) => {
        cumulative *= 1 + point.value;
        peak = Math.max(peak, cumulative);
        return { time: chartTimeFromTimestamp(point.timestamp), value: cumulative / peak - 1 };
      })
    }];
  }

  function rollingStd(points: TimeSeriesPoint[], window = 21) {
    return points
      .map((point, index) => {
        if (index + 1 < window) return null;
        const slice = points.slice(index + 1 - window, index + 1).map((item) => item.value);
        const mean = slice.reduce((sum, value) => sum + value, 0) / slice.length;
        const variance = slice.reduce((sum, value) => sum + (value - mean) ** 2, 0) / Math.max(slice.length - 1, 1);
        return { time: chartTimeFromTimestamp(point.timestamp), value: Math.sqrt(variance) * Math.sqrt(252) };
      })
      .filter((point): point is ChartPoint => point !== null);
  }

  function rollingBeta(points: TimeSeriesPoint[], benchmark: TimeSeriesPoint[], window: number) {
    const byDate = new Map(benchmark.map((point) => [point.timestamp, point.value]));
    const aligned = points
      .map((point) => ({ ts: point.timestamp, perf: point.value, benchmark: byDate.get(point.timestamp) }))
      .filter((point): point is { ts: string; perf: number; benchmark: number } => point.benchmark != null);
    return aligned
      .map((point, index) => {
        if (index + 1 < window) return null;
        const slice = aligned.slice(index + 1 - window, index + 1);
        const pm = slice.reduce((sum, item) => sum + item.perf, 0) / slice.length;
        const bm = slice.reduce((sum, item) => sum + item.benchmark, 0) / slice.length;
        const cov = slice.reduce((sum, item) => sum + (item.perf - pm) * (item.benchmark - bm), 0) / Math.max(slice.length - 1, 1);
        const variance = slice.reduce((sum, item) => sum + (item.benchmark - bm) ** 2, 0) / Math.max(slice.length - 1, 1);
        return variance > 0 ? { time: chartTimeFromTimestamp(point.ts), value: cov / variance } : null;
      })
      .filter((point): point is ChartPoint => point !== null);
  }

  function riskBaseValue() {
    return result?.metrics.covered_portfolio_value || result?.metrics.portfolio_value || null;
  }

  function buildFrontierPlot(points: RiskFrontierPoint[]): FrontierPlotModel {
    const raw = points
      .filter((point) => Number.isFinite(point.annual_vol) && Number.isFinite(point.annual_return))
      .map((point) => ({
        label: point.label,
        kind: point.kind,
        annualReturn: point.annual_return,
        annualVol: point.annual_vol,
        sharpe: point.sharpe,
        historyRows: point.history_rows ?? null,
        historyStart: point.history_start ?? null,
        historyEnd: point.history_end ?? null,
        sourceProvider: point.source_provider ?? null,
        x: 0,
        y: 0,
        clipped: false,
      }));
    const portfolioLabels = new Set(
      raw
        .filter((point) => point.kind === "asset" || point.kind === "candidate" || point.kind === "current")
        .map((point) => normalizeFrontierLabel(point.label))
        .filter(Boolean)
    );
    const seen = new Set<string>();
    const clean = raw.filter((point) => {
      if (!isVisibleFrontierKind(point.kind)) return false;
      if (point.kind === "cached_equity_asset" && portfolioLabels.has(normalizeFrontierLabel(point.label))) {
        return false;
      }
      const dedupeKey = `${point.kind}:${normalizeFrontierLabel(point.label)}`;
      if (seen.has(dedupeKey)) return false;
      seen.add(dedupeKey);
      return true;
    });
    if (!clean.length) return { points: [], frontierPath: "", xMin: 0, xMax: 0, yMin: 0, yMax: 0 };
    const domainClean = clean.filter((point) => !isHiddenReferenceAsset(point));
    const core = domainClean.filter((point) => !isCachedEquityKind(point.kind));
    const cached = domainClean.filter((point) => isCachedEquityKind(point.kind));
    const xValues = boundedDomainValues(core.map((point) => point.annualVol), cached.map((point) => point.annualVol));
    const yValues = boundedDomainValues(core.map((point) => point.annualReturn), cached.map((point) => point.annualReturn));
    const xMinRaw = Math.min(...xValues);
    const xMaxRaw = Math.max(...xValues);
    const yMinRaw = Math.min(...yValues);
    const yMaxRaw = Math.max(...yValues);
    const xPad = Math.max((xMaxRaw - xMinRaw) * 0.08, 0.01);
    const yPad = Math.max((yMaxRaw - yMinRaw) * 0.12, 0.02);
    const xMin = Math.max(0, xMinRaw - xPad);
    const xMax = xMaxRaw + xPad;
    const yMin = yMinRaw - yPad;
    const yMax = yMaxRaw + yPad;
    const width = Math.max(xMax - xMin, 1e-9);
    const height = Math.max(yMax - yMin, 1e-9);
    const plotted = clean.map((point) => ({
      ...point,
      x: clamp(((point.annualVol - xMin) / width) * 100, 0, 100),
      y: clamp(100 - ((point.annualReturn - yMin) / height) * 100, 0, 100),
      clipped: point.annualVol < xMin || point.annualVol > xMax || point.annualReturn < yMin || point.annualReturn > yMax,
    }));
    const frontierPath = plotted
      .filter((point) => point.kind === "frontier")
      .sort((left, right) => left.annualVol - right.annualVol)
      .map((point, index) => `${index === 0 ? "M" : "L"} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
      .join(" ");
    return { points: plotted, frontierPath, xMin, xMax, yMin, yMax };
  }

  function isVisibleFrontierKind(kind: string) {
    return kind === "current" || kind === "candidate" || kind === "frontier" || kind === "asset" || kind === "risk_free" || kind === "cached_equity_asset" || kind === "cached_equity_frontier";
  }

  function buildDependencyLayout(network: RiskDependencyNetwork | null, width: number, height: number): DependencyPlotNode[] {
    if (!network?.nodes?.length || width <= 0 || height <= 0) {
      return [];
    }
    const w = Math.max(width, 320);
    const h = Math.max(height, 280);
    const cx = w / 2;
    const cy = h / 2;
    const clusterIds = [...new Set(network.nodes.map((node) => node.cluster_id))].sort((a, b) => a - b);
    const clusterIndex = new Map(clusterIds.map((id, index) => [id, index]));
    const maxWeight = Math.max(...network.nodes.map((node) => Math.abs(node.portfolio_weight ?? 0)), 0.0001);
    const maxCentrality = Math.max(...network.nodes.map((node) => node.centrality ?? 0), 0.0001);
    return network.nodes.map((node, index) => {
      const ci = clusterIndex.get(node.cluster_id) ?? 0;
      const clusterAngle = (ci / Math.max(clusterIds.length, 1)) * Math.PI * 2 - Math.PI / 2;
      const clusterRadius = Math.min(w, h) * 0.28;
      const members = network.nodes.filter((candidate) => candidate.cluster_id === node.cluster_id);
      const memberIndex = Math.max(0, members.findIndex((candidate) => candidate.symbol === node.symbol));
      const memberAngle = (memberIndex / Math.max(members.length, 1)) * Math.PI * 2 + clusterAngle;
      const localRadius = Math.min(86, Math.max(22, members.length * 3.1));
      const jitter = ((index % 5) - 2) * 3;
      const baseX = cx + Math.cos(clusterAngle) * clusterRadius;
      const baseY = cy + Math.sin(clusterAngle) * clusterRadius * 0.78;
      const weightBoost = node.is_portfolio ? 4.5 * Math.sqrt(Math.abs(node.portfolio_weight ?? 0) / maxWeight) : 0;
      const centralBoost = 2.5 * Math.sqrt((node.centrality ?? 0) / maxCentrality);
      return {
        ...node,
        x: Math.max(18, Math.min(w - 18, baseX + Math.cos(memberAngle) * (localRadius + jitter))),
        y: Math.max(18, Math.min(h - 18, baseY + Math.sin(memberAngle) * (localRadius * 0.68 + jitter))),
        r: node.is_portfolio ? 5.8 + weightBoost : 2.7 + centralBoost,
      };
    });
  }

  function zoomDependency(multiplier: number, originX = dependencyW / 2, originY = Math.max(260, dependencyH - 27) / 2) {
    const nextZoom = clamp(dependencyZoom * multiplier, DEPENDENCY_MIN_ZOOM, DEPENDENCY_MAX_ZOOM);
    if (Math.abs(nextZoom - dependencyZoom) < 0.001) return;
    const graphH = Math.max(260, dependencyH - 27);
    const centerX = dependencyW / 2;
    const centerY = graphH / 2;
    const scale = nextZoom / dependencyZoom;
    dependencyPanX = originX - centerX - scale * (originX - centerX - dependencyPanX);
    dependencyPanY = originY - centerY - scale * (originY - centerY - dependencyPanY);
    dependencyZoom = nextZoom;
  }

  function resetDependencyViewport() {
    dependencyZoom = DEPENDENCY_DEFAULT_ZOOM;
    dependencyPanX = 0;
    dependencyPanY = 0;
    dependencyDrag = null;
  }

  function handleDependencyWheel(event: WheelEvent, graphH: number) {
    const target = event.currentTarget as SVGSVGElement;
    const rect = target.getBoundingClientRect();
    const originX = event.clientX - rect.left;
    const originY = event.clientY - rect.top;
    zoomDependency(event.deltaY < 0 ? 1.14 : 0.88, clamp(originX, 0, dependencyW), clamp(originY, 0, graphH));
  }

  function startDependencyPan(event: PointerEvent) {
    if (event.button !== 0) return;
    const target = event.currentTarget as SVGSVGElement;
    target.setPointerCapture(event.pointerId);
    dependencyDrag = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      panX: dependencyPanX,
      panY: dependencyPanY,
    };
  }

  function moveDependencyPan(event: PointerEvent) {
    if (!dependencyDrag || dependencyDrag.pointerId !== event.pointerId) return;
    dependencyPanX = dependencyDrag.panX + event.clientX - dependencyDrag.startX;
    dependencyPanY = dependencyDrag.panY + event.clientY - dependencyDrag.startY;
  }

  function endDependencyPan(event: PointerEvent) {
    if (dependencyDrag?.pointerId !== event.pointerId) return;
    const target = event.currentTarget as SVGSVGElement;
    if (target.hasPointerCapture(event.pointerId)) {
      target.releasePointerCapture(event.pointerId);
    }
    dependencyDrag = null;
  }

  function isCachedEquityKind(kind: string) {
    return kind === "cached_equity_asset" || kind === "cached_equity_frontier" || kind === "cached_equity_candidate";
  }

  function isHiddenReferenceAsset(point: Pick<FrontierPlotPoint, "kind" | "annualReturn">) {
    return point.kind === "cached_equity_asset" && point.annualReturn < 0;
  }

  function normalizeFrontierLabel(value: string) {
    return String(value || "").trim().toUpperCase().replace(/[^A-Z0-9]/g, "");
  }

  function boundedDomainValues(core: number[], cached: number[]) {
    const finiteCore = core.filter(Number.isFinite);
    const finiteCached = cached.filter(Number.isFinite);
    if (!finiteCached.length) return finiteCore.length ? finiteCore : [0];
    const boundedCached =
      finiteCached.length >= 8
        ? [
            quantile(finiteCached, 0.1),
            quantile(finiteCached, 0.9),
          ]
        : finiteCached;
    return finiteCore.length ? [...finiteCore, ...boundedCached] : boundedCached;
  }

  function quantile(values: number[], q: number) {
    const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
    if (!sorted.length) return 0;
    const position = (sorted.length - 1) * q;
    const lower = Math.floor(position);
    const upper = Math.ceil(position);
    if (lower === upper) return sorted[lower];
    const weight = position - lower;
    return sorted[lower] * (1 - weight) + sorted[upper] * weight;
  }

  function clamp(value: number, min: number, max: number) {
    return Math.min(Math.max(value, min), max);
  }

  function viridisColor(t: number): string {
    const v = Math.max(0, Math.min(1, t));
    const stops: [number, [number, number, number]][] = [
      [0.0,  [68,   1,  84]],
      [0.25, [59,  82, 139]],
      [0.5,  [33, 145, 140]],
      [0.75, [94, 201,  98]],
      [1.0,  [253, 231,  37]],
    ];
    for (let i = 1; i < stops.length; i++) {
      if (v <= stops[i][0]) {
        const [t0, [r0, g0, b0]] = stops[i - 1];
        const [t1, [r1, g1, b1]] = stops[i];
        const f = (v - t0) / (t1 - t0);
        return `rgb(${Math.round(r0 + f * (r1 - r0))},${Math.round(g0 + f * (g1 - g0))},${Math.round(b0 + f * (b1 - b0))})`;
      }
    }
    return "rgb(253,231,37)";
  }

  function smoothSvgPath(points: Array<{ px: number; py: number }>) {
    if (points.length < 2) return "";
    if (points.length === 2) {
      return `M ${points[0].px.toFixed(1)} ${points[0].py.toFixed(1)} L ${points[1].px.toFixed(1)} ${points[1].py.toFixed(1)}`;
    }
    const tension = 0.15;
    return points
      .map((point, index) => {
        if (index === 0) return `M ${point.px.toFixed(1)} ${point.py.toFixed(1)}`;
        const previous = points[index - 1];
        const beforePrevious = points[Math.max(0, index - 2)];
        const next = points[Math.min(points.length - 1, index + 1)];
        const cp1x = previous.px + (point.px - beforePrevious.px) * tension;
        const cp1y = previous.py + (point.py - beforePrevious.py) * tension;
        const cp2x = point.px - (next.px - previous.px) * tension;
        const cp2y = point.py - (next.py - previous.py) * tension;
        return `C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)} ${cp2x.toFixed(1)} ${cp2y.toFixed(1)} ${point.px.toFixed(1)} ${point.py.toFixed(1)}`;
      })
      .join(" ");
  }

  function frontierEnvelopePath(points: Array<{ px: number; py: number; annualVol: number; annualReturn: number }>) {
    const clean = points
      .filter((point) => Number.isFinite(point.px) && Number.isFinite(point.py))
      .sort((left, right) => left.annualVol - right.annualVol);
    if (clean.length < 2) return smoothSvgPath(clean);

    const upper: typeof clean = [];
    for (const point of clean) {
      const previous = upper.at(-1);
      if (!previous) {
        upper.push(point);
        continue;
      }
      if (point.px - previous.px < 18) {
        if (point.annualReturn >= previous.annualReturn) {
          upper[upper.length - 1] = point;
        }
        continue;
      }
      upper.push(point);
    }

    const first = clean[0];
    const last = clean[clean.length - 1];
    const displayPoints = [first, ...upper.filter((point) => point !== first && point !== last), last];
    const deduped = displayPoints.filter((point, index, rows) => index === 0 || point.px !== rows[index - 1].px || point.py !== rows[index - 1].py);
    if (deduped.length < 3) return smoothSvgPath(deduped);

    return deduped
      .map((point, index) => {
        if (index === 0) return `M ${point.px.toFixed(1)} ${point.py.toFixed(1)}`;
        const previous = deduped[index - 1];
        const dx = point.px - previous.px;
        return `C ${(previous.px + dx * 0.45).toFixed(1)} ${previous.py.toFixed(1)} ${(point.px - dx * 0.45).toFixed(1)} ${point.py.toFixed(1)} ${point.px.toFixed(1)} ${point.py.toFixed(1)}`;
      })
      .join(" ");
  }

  $: cumulativeChart = (() => {
    const rows: ChartSeries[] = [];
    const portfolio = cumulativeSeries(result?.portfolio_return_points ?? [], "portfolio", "Portfolio", "var(--chart-primary)");
    const benchmark = cumulativeSeries(result?.benchmark_return_points ?? [], "benchmark", benchmarkLabel, "var(--chart-secondary)");
    if (portfolio) rows.push(portfolio);
    if (benchmark) rows.push(benchmark);
    return rows;
  })();

  $: rollingVolChart = (() => {
    const data = rollingStd(result?.portfolio_return_points ?? []);
    return data.length ? [{ id: "rolling-vol", label: "Rolling Vol", color: "var(--chart-primary)", type: "line", data }] : [];
  })();

  $: rollingBetaChart = (() => {
    const data = rollingBeta(result?.portfolio_return_points ?? [], result?.benchmark_return_points ?? [], betaWindow);
    return data.length ? [{ id: "rolling-beta", label: "Rolling Beta", color: "var(--chart-primary)", type: "line", data }] : [];
  })();

  $: drawdownChart = drawdownSeries(result?.portfolio_return_points ?? []);
  $: realizedReturns = result?.portfolio_return_points?.map((point) => point.value) ?? [];

  $: realizedMarkers = [
    { label: "Hist VaR", value: riskBaseValue() ? -(result?.metrics.historical_var ?? 0) / (riskBaseValue() ?? 1) : null, color: "var(--warning)" },
    { label: "Hist ES", value: riskBaseValue() ? -(result?.metrics.historical_cvar ?? 0) / (riskBaseValue() ?? 1) : null, color: "var(--chart-negative)" },
  ];

  $: monteCarloMarkers = [
    { label: "MC VaR", value: riskBaseValue() ? -(result?.metrics.monte_carlo_var ?? 0) / (riskBaseValue() ?? 1) : null, color: "var(--warning)" },
    { label: "MC ES", value: riskBaseValue() ? -(result?.metrics.monte_carlo_cvar ?? 0) / (riskBaseValue() ?? 1) : null, color: "var(--chart-negative)" },
  ];

  $: fanHistory = (() => {
    const perf = result?.portfolio_return_points ?? [];
    if (perf.length < 2) return [];
    const recent = perf.slice(-40);
    let cumulative = 1;
    const points = recent.map((point, index) => {
      cumulative *= 1 + point.value;
      return { index: index - recent.length + 1, value: cumulative };
    });
    const terminal = points.at(-1)?.value ?? 1;
    return points.map((point) => ({ index: point.index, value: terminal !== 0 ? point.value / terminal : point.value }));
  })();

  $: frontierPlot = buildFrontierPlot(workspace.frontierPoints);

  $: riskContributionBars = workspace.riskContributors.slice(0, 8).map((item) => ({
    label: item.symbol,
    value: item.contribution ?? 0,
    tone: (item.contribution ?? 0) >= 0 ? "positive" : "negative",
    meta: `${pct(item.weight)} wt | ${currency(item.componentVar)} component VaR`,
  }));

  $: weightBars = workspace.holdings.slice(0, 10).map((item) => ({
    label: item.symbol,
    value: item.weight ?? 0,
    tone: (item.weight ?? 0) >= 0 ? "positive" : "negative",
    meta: `${currency(item.marketValue)} | ${item.qualityFlag}`,
  }));

  $: exposureBars = workspace.exposureBreakdown.map((item) => ({
    label: item.category,
    value: item.weight,
    tone: item.weight >= 0 ? "positive" : "negative",
    meta: `${pct(item.volatilityContribution)} risk contribution`,
  }));

  $: scenarioBars = workspace.stressLegs.filter((item) => item.pnl != null).slice(0, 10).map((item) => ({
    label: item.symbol,
    value: item.pnl ?? 0,
    tone: (item.pnl ?? 0) >= 0 ? "positive" : "negative",
    meta: `${pct(item.episodeReturn)} in episode | ${pct(item.weight)} weight`,
  }));

  $: optimizationBars = workspace.candidates.slice(0, 10).map((item) => ({
    label: item.symbol,
    value: item.delta ?? 0,
    tone: (item.delta ?? 0) >= 0 ? "positive" : "negative",
    meta: `${pct(item.currentWeight)} to ${pct(item.proposedWeight)} | ${item.constraintFlag}`,
  }));
</script>

<section class="view">
  <article class="panel header-panel">
    <div class="header-top">
      <span class="title">Risk Workspace</span>
      <span class="subtitle">{workspace.context.sourceLabel} · {workspace.context.baseCurrency}</span>
      {#if selectedSource === "strategy_lab_book"}
        <span class="header-attach"><AttachToIdea target={riskAttach.target} disabledReason={riskAttach.reason} /></span>
      {/if}
    </div>
    <div class="mode-kpi-row">
      <div class="mode-bar" role="tablist" aria-label="Risk modes">
        {#each modes as riskMode}
          <button
            class="mode-btn"
            type="button"
            class:selected={activeMode === riskMode.id}
            role="tab"
            aria-selected={activeMode === riskMode.id}
            on:click={() => (activeMode = riskMode.id)}
          >
            {riskMode.label}
          </button>
        {/each}
      </div>
      <div class="header-kpis">
        {#each headerKpis as kpi}
          <div class="header-kpi">
            <span>{kpi.label}</span>
            <strong class={toneClass(kpi.tone)}>{kpi.value}</strong>
          </div>
        {/each}
      </div>
    </div>
  </article>

  {#if workingAnalysis}
    <CopilotRiskWorkingAnalysis analysis={workingAnalysis} />
  {/if}

  <article class="panel controls-card">
    <div class="controls-bar">
      <label class="control source-control"><span>Source</span>
        <select class="form-control" bind:value={selectedSource}>
          {#each availableRiskSources as source}
            <option value={source.id}>{source.label}</option>
          {/each}
        </select>
      </label>
      <label class="control"><span>Benchmark</span><input class="form-control" bind:value={benchmarkSymbol} /></label>
      <label class="control"><span>Lookback</span>
        <select class="form-control" bind:value={lookbackDays}>
          {#each STANDARD_LOOKBACKS as days}<option value={days}>{days}D</option>{/each}
          <!-- Un lookback del libro fuera de la lista se muestra en vez de dejar el control en blanco. -->
          {#if !STANDARD_LOOKBACKS.includes(lookbackDays)}<option value={lookbackDays}>{lookbackDays}D</option>{/if}
        </select>
      </label>
      <label class="control"><span>Frequency</span>
        <select class="form-control" bind:value={returnFrequency}>
          <option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>
        </select>
      </label>
      <label class="control"><span>Confidence</span><select class="form-control" bind:value={confidence}><option value={0.9}>90%</option><option value={0.95}>95%</option><option value={0.99}>99%</option></select></label>
      <label class="control"><span>Horizon</span><select class="form-control" bind:value={horizonDays}><option value={1}>1D</option><option value={10}>10D</option><option value={21}>21D</option></select></label>
      <label class="control"><span>Beta win.</span><select class="form-control" bind:value={betaWindow}><option value={63}>63D</option><option value={126}>126D</option><option value={252}>252D</option></select></label>
      <label class="control"><span>MC horiz.</span><select class="form-control" bind:value={mcHorizonDays}><option value={5}>5D</option><option value={10}>10D</option><option value={21}>21D</option><option value={63}>63D</option></select></label>
      <label class="control"><span>MC model</span><select class="form-control" bind:value={mcSimulationModel}><option value="Gaussian">Gaussian</option><option value="Bootstrap">Bootstrap</option></select></label>
      <label class="control"><span>Sims</span><select class="form-control" bind:value={mcNumSimulations}><option value={1000}>1k</option><option value={2000}>2k</option><option value={5000}>5k</option></select></label>
      <div class="actions">
        {#if strategyLabResearchBook && selectedSource !== "strategy_lab_book"}
          <button class="btn action-btn" on:click={loadStrategyBook} disabled={loading}>
            Load Strategy Book
          </button>
        {/if}
        <button class="btn action-btn" on:click={() => submit("core")} disabled={loading || !computeSnapshot}>
          {loading && activeComputeMethod === "core" ? "Computing" : "Compute Core"}
        </button>
        <button class="btn is-primary action-btn" on:click={() => submit("monteCarlo")} disabled={loading || !computeSnapshot}>
          {loading && activeComputeMethod === "monteCarlo" ? "Running" : "Run MC"}
        </button>
      </div>
    </div>
    {#if sourceView.pendingRecompute}
      <p class="source-pending">
        Showing {renderedSourceLabel}. Compute to analyze {selectedSourceLabel}.
      </p>
    {/if}
    {#if result?.metrics}
      <p class="analysis-window">{describeAnalysisWindow(result)}</p>
    {/if}
  </article>

  {#if activeMode === "overview"}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
        {#if result?.monte_carlo?.fan_percentiles}
          <div class="two-col">
            <article class="panel is-flush chart-panel">{@render PanelTitle("Cumulative Return vs Benchmark")}<TimeSeriesChart series={cumulativeChart} height={240} emptyMessage="Run a risk pass to populate portfolio and benchmark return history" /></article>
            <article class="panel is-flush chart-panel">{@render PanelTitle("Forward Path Envelope")}<FanChart series={result.monte_carlo.fan_percentiles} history={fanHistory} samplePaths={result.monte_carlo.sample_paths} height={240} emptyMessage="Monte Carlo fan chart unavailable" /></article>
          </div>
        {:else}
          <article class="panel is-flush chart-panel">{@render PanelTitle("Cumulative Return vs Benchmark")}<TimeSeriesChart series={cumulativeChart} height={260} emptyMessage="Run a risk pass to populate portfolio and benchmark return history" /></article>
        {/if}
        <div class="two-col">
          <article class="panel is-flush chart-panel">{@render PanelTitle("Rolling Volatility")}<TimeSeriesChart series={rollingVolChart} height={220} emptyMessage="Need at least 21 observations" /></article>
          <article class="panel is-flush chart-panel">{@render PanelTitle("Rolling Beta")}<TimeSeriesChart series={rollingBetaChart} height={220} emptyMessage="Need benchmark overlap for selected beta window" /></article>
        </div>
        {#if result?.monte_carlo?.terminal_returns}
          <div class="two-col">
            <article class="panel is-flush chart-panel">{@render PanelTitle("Drawdown Strip")}<TimeSeriesChart series={drawdownChart} height={200} emptyMessage="Drawdown history unavailable" /></article>
            <article class="panel is-flush chart-panel">{@render PanelTitle("MC Terminal Distribution")}<DistributionChart values={result.monte_carlo.terminal_returns} markers={monteCarloMarkers} height={200} emptyMessage="Monte Carlo distribution unavailable" /></article>
          </div>
        {:else}
          <article class="panel is-flush chart-panel">{@render PanelTitle("Drawdown Strip")}<TimeSeriesChart series={drawdownChart} height={180} emptyMessage="Drawdown history unavailable" /></article>
        {/if}
        {@render RiskContributorsTable(workspace.riskContributors, workspace.contributionTailDays)}
        </div>
        <aside class="support-column">
        {@render RankPanel("Top Risk Contributors", riskContributionBars)}
        {@render SimpleTable("Largest Movers", ["Symbol", "P&L", "Weight", "Flag"], workspace.largestMovers)}
        {@render SimpleTable("Concentration Flags", ["Type", "Name", "Value", "Rule"], workspace.concentrationFlags)}
        {@render ListPanel("What Changed", workspace.whatChanged)}
        {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {:else if activeMode === "exposures"}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
          {@render RankPanel("Position Weight", weightBars)}
          {@render RankPanel("Sector / Asset-Class Exposure", exposureBars)}
          {@render HoldingsTable(workspace.holdings)}
        </div>
        <aside class="support-column">
          {@render ExposureTable(workspace.exposureBreakdown)}
          {@render SimpleTable("Currency Exposure", ["Currency", "Weight", "Contribution", "Status"], workspace.exposureBreakdown.map((row) => ({ cells: [row.category === "Cash" ? workspace.context.baseCurrency : "Mixed", pct(row.weight), pct(row.volatilityContribution), row.label] })))}
          {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {:else if activeMode === "drawdowns"}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
        <article class="panel is-flush chart-panel">{@render PanelTitle("Portfolio Equity Curve")}<TimeSeriesChart series={cumulativeChart} height={260} emptyMessage="Run a risk pass to populate equity curve" /></article>
        <article class="panel is-flush chart-panel">{@render PanelTitle("Underwater Chart vs Benchmark")}<TimeSeriesChart series={drawdownChart} height={240} emptyMessage="Drawdown curve unavailable" /></article>
        <div class="two-col">
          <article class="panel is-flush chart-panel">{@render PanelTitle("Rolling Downside Volatility")}<TimeSeriesChart series={rollingVolChart} height={220} emptyMessage="Need enough observations" /></article>
          <article class="panel is-flush chart-panel">{@render PanelTitle("Return Distribution")}<DistributionChart values={realizedReturns} markers={realizedMarkers} height={220} emptyMessage="Return distribution unavailable" /></article>
        </div>
        {@render DrawdownTable(workspace.drawdownEpisodes)}
        </div>
        <aside class="support-column">
          {@render SimpleTable("Worst Single-Period Returns", ["Date", "Portfolio", "Benchmark", "Active", "Top losers"], workspace.worstReturns)}
          {@render SimpleTable("Position Drawdown Contribution", ["Symbol", "Return", "Start weight", "Loss contribution"], workspace.positionDrawdownContributions)}
          {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {:else if activeMode === "correlation"}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
        <article class="panel dependency-panel">{@render PanelTitle("Dependency Network")}{@render DependencyNetwork(workspace.dependencyNetwork)}</article>
        <article class="panel is-flush heatmap-panel">{@render PanelTitle("Correlation Heatmap")}{@render CorrelationHeatmap(workspace.correlationMatrix)}</article>
        <div class="two-col">
          <article class="panel is-flush chart-panel">{@render PanelTitle("Rolling Correlation To Benchmark")}<TimeSeriesChart series={rollingBetaChart} height={220} emptyMessage="Correlation series requires benchmark overlap" /></article>
          <article class="panel">{@render PanelTitle("Normal vs Stress Correlation")}{@render StressCompare(stressCorrelation)}</article>
        </div>
        {@render SimpleTable("Highest Correlated Pairs", ["Pair", "Corr", "Read"], workspace.correlatedPairs)}
        </div>
        <aside class="support-column">
          {@render SimpleTable("Dependency Clusters", ["Cluster", "Held", "Weight", "Vol", "Density", "Central"], workspace.dependencyClusterRows)}
          {@render SimpleTable("Portfolio Neighbors", ["Held", "Neighbor", "Partial", "Cluster", "Centrality"], workspace.dependencyNeighborRows)}
          {@render SimpleTable("Diversification Warnings", ["Cluster", "Members", "Weight", "Avg corr", "Risk contribution"], workspace.diversificationWarnings)}
          {@render SimpleTable("Benchmark Sensitivity", ["Symbol", "Beta", "Corr", "R2", "Tracking contribution"], workspace.benchmarkSensitivity)}
          {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {:else if activeMode === "scenarios"}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
          {@render StressEpisodeTable(workspace.stressEpisodes, workspace.selectedEpisode, workspace.stressState, workspace.stressCoverageSummary)}
          <!-- Sin ningún episodio cubierto no hay impacto por posición que enseñar (GUA-20261021-9). -->
          {#if !workspace.stressCoverageSummary}
            {@render RankPanel(`Episode P&L by Position${workspace.selectedEpisode ? ` · ${workspace.selectedEpisode.label}` : ""}`, scenarioBars, "currency")}
            {@render StressLegTable(workspace.stressLegs, workspace.selectedEpisode)}
          {/if}
        </div>
        <aside class="support-column">
          {@render SimpleTable("Volatility Regimes", ["Regime", "Days", "Ann. vol", "1d VaR", "1d ES", "Corr"], workspace.regimeRows)}
          {#if workspace.regimeNote}<p class="muted regime-note">{workspace.regimeNote}</p>{/if}
          {@render SimpleTable("Benchmark Shocks (beta estimate)", ["Shock", "Book", "P&L"], workspace.betaShockRows)}
          {@render ListPanel("Scenario Method", workspace.scenarioAssumptions)}
          {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {:else}
    <div class="mode-shell">
      <div class="workspace-grid">
        <div class="primary-column">
          <article class="panel is-flush chart-panel">{@render PanelTitle("Efficient Frontier")}{@render FrontierChart(frontierPlot, workspace.frontierMessage)}</article>
          {@render RankPanel("Weight Changes Before / After", optimizationBars)}
          {@render CandidateTable(workspace.candidates)}
        </div>
        <aside class="support-column">
          {@render SimpleTable("Optimization Comparison", ["Candidate", "Vol", "Score", "Max wt", "Status"], workspace.optimizationComparison)}
          {@render SimpleTable("Constraint Panel", ["Constraint", "Setting", "Note"], workspace.constraints)}
          {@render ListPanel("Diagnostics", workspace.diagnostics)}
          {@render SharedAlerts()}
        </aside>
      </div>
    </div>
  {/if}
</section>

{#snippet PanelTitle(title: string)}
  <header class="panel-title"><span>{title}</span></header>
{/snippet}

{#snippet SharedAlerts()}
  {@render ListPanel("Risk Alerts", workspace.alerts)}
  {@render ListPanel("Provenance / Coverage", [...workspace.provenance, ...workspace.coverageWarnings.slice(0, 6)])}
{/snippet}

{#snippet RankPanel(title: string, items: RankBarItem[], format: "percent" | "currency" = "percent")}
  <article class="panel rank-panel">
    {@render PanelTitle(title)}
    <BarRankChart items={items} emptyMessage="No ranked data available" formatValue={(value) => format === "currency" ? currency(value) : pct(value)} />
  </article>
{/snippet}

{#snippet ListPanel(title: string, rows: string[])}
  <article class="panel list-panel">
    {@render PanelTitle(title)}
    {#if rows.length}
      <div class="list">
        {#each rows as row}<p class="prose">{row}</p>{/each}
      </div>
    {:else}
      <p class="muted">No active items.</p>
    {/if}
  </article>
{/snippet}

{#snippet SimpleTable(title: string, headers: string[], rows: RiskTableRow[])}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">{title}<span>{rows.length} rows</span></header>
    <table class="data-table is-nowrap">
      <thead><tr>{#each headers as header}<th>{header}</th>{/each}</tr></thead>
      <tbody>
        {#if rows.length}
          {#each rows as row}
            <!-- El tono va solo a las celdas que llevan la señal, no al símbolo ni a la regla. -->
            <tr>{#each row.cells as cell, index}<td class={row.toneCells?.includes(index) ? toneClass(row.tone) : ""} class:absent={cellValue(cell) === "N/A"}>{cellValue(cell)}</td>{/each}</tr>
          {/each}
        {:else}
          <tr class="empty-row"><td colspan={headers.length}>No rows available.</td></tr>
        {/if}
      </tbody>
    </table>
  </article>
{/snippet}

{#snippet HoldingsTable(rows: HoldingRiskRow[])}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">Holdings<span>{rows.length} rows</span></header>
    <table class="data-table is-nowrap">
      <thead><tr><th>Symbol</th><th>Name</th><th>Asset class</th><th>Weight</th><th>Market value</th><th>P&L</th><th>Vol</th><th>Beta</th><th>Risk contribution</th><th>Flag</th></tr></thead>
      <tbody>
        {#each rows as row}
          <tr><td>{row.symbol}</td><td>{row.name}</td><td>{row.assetClass}</td><td class:absent={pct(row.weight) === "N/A"}>{pct(row.weight)}</td><td class:absent={currency(row.marketValue) === "N/A"}>{currency(row.marketValue)}</td><td class={row.pnl == null ? "" : row.pnl >= 0 ? "positive" : "negative"}>{currency(row.pnl)}</td><td class:absent={pct(row.volatility) === "N/A"}>{pct(row.volatility)}</td><td class:absent={fmt(row.beta, 2) === "N/A"}>{fmt(row.beta, 2)}</td><td class:absent={pct(row.riskContribution) === "N/A"}>{pct(row.riskContribution)}</td><td class:warning={row.qualityFlag !== "OK"}>{row.qualityFlag}</td></tr>
        {/each}
      </tbody>
    </table>
  </article>
{/snippet}

{#snippet RiskContributorsTable(rows: RiskContributionRow[], tailDays: number | null)}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">
      Contribution Detail
      <span>{rows.length} rows{tailDays ? ` · ES over ${tailDays} worst days` : ""}</span>
    </header>
    <table class="data-table is-nowrap">
      <thead>
        <tr>
          <th>Symbol</th>
          <th>Weight</th>
          <th>Vol</th>
          <th title="Share of portfolio variance (parametric, assumes normal returns).">Var %</th>
          <th title="Parametric component VaR: adds up to the parametric VaR.">Param VaR</th>
          <th title="Share of the historical expected shortfall (CVaR).">ES %</th>
          <th title="Average loss of the position on the worst historical days; adds up to the historical CVaR.">Tail ES</th>
        </tr>
      </thead>
      <tbody>{#each rows as row}<tr><td>{row.symbol}</td><td class:absent={pct(row.weight) === "N/A"}>{pct(row.weight)}</td><td class:absent={pct(row.volatility) === "N/A"}>{pct(row.volatility)}</td><td class:absent={pct(row.contribution) === "N/A"}>{pct(row.contribution)}</td><td class:absent={currency(row.componentVar) === "N/A"}>{currency(row.componentVar)}</td><td class:absent={pct(row.esShare) === "N/A"}>{pct(row.esShare)}</td><td class:absent={currency(row.componentEs) === "N/A"}>{currency(row.componentEs)}</td></tr>{/each}</tbody>
    </table>
  </article>
{/snippet}

{#snippet ExposureTable(rows: ExposureBreakdownRow[])}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">Exposure Breakdown<span>{rows.length} rows</span></header>
    <table class="data-table is-nowrap">
      <thead><tr><th>Sector/category</th><th>Weight</th><th>Vol contribution</th><th>Benchmark</th><th>Active</th><th>Label</th></tr></thead>
      <tbody>{#each rows as row}<tr><td>{row.category}</td><td class:absent={pct(row.weight) === "N/A"}>{pct(row.weight)}</td><td class:absent={pct(row.volatilityContribution) === "N/A"}>{pct(row.volatilityContribution)}</td><td class:absent={pct(row.benchmarkWeight) === "N/A"}>{pct(row.benchmarkWeight)}</td><td class:absent={pct(row.activeWeight) === "N/A"}>{pct(row.activeWeight)}</td><td>{row.label}</td></tr>{/each}</tbody>
    </table>
  </article>
{/snippet}

{#snippet DrawdownTable(rows: DrawdownEpisode[])}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">Worst Drawdown Episodes<span>{rows.length} rows</span></header>
    <table class="data-table is-nowrap">
      <thead><tr><th>Start</th><th>Trough</th><th>Recovery</th><th>Depth</th><th>Duration</th><th>Benchmark DD</th><th>Main contributors</th></tr></thead>
      <tbody>{#each rows as row}<tr><td>{row.startDate}</td><td>{row.troughDate}</td><td>{row.recoveryDate}</td><td class="negative" class:absent={pct(row.depth) === "N/A"}>{pct(row.depth)}</td><td>{row.duration}</td><td class:absent={pct(row.benchmarkDrawdown) === "N/A"}>{pct(row.benchmarkDrawdown)}</td><td>{row.contributors}</td></tr>{/each}</tbody>
    </table>
  </article>
{/snippet}

{#snippet StressEpisodeTable(rows: StressEpisodeRow[], selected: StressEpisodeRow | null, state: "idle" | "loading" | "ready", summary: string | null)}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">
      Historical Stress Replay
      <span>{state === "loading" ? "Loading…" : `${rows.filter((row) => row.bookReturn != null).length} / ${rows.length} covered`}</span>
    </header>
    <table class="data-table is-nowrap">
      <thead>
        <tr>
          <th>Episode</th>
          <th title="Equity: S&P 500 peak to trough. Commodity: Brent front-month settlement window.">Type</th>
          <th>Window</th>
          <th>Book</th>
          <th>Benchmark</th>
          <th>Active</th>
          <th title="Largest peak-to-trough fall of the book inside the episode.">Max DD</th>
          <th>Worst day</th>
          <th title="Share of gross exposure with price history for the window.">Coverage</th>
        </tr>
      </thead>
      <tbody>
        {#if summary && state === "ready"}
          <!-- Una línea con la ventana del libro en vez de una fila "No history" por episodio. -->
          <tr class="empty-row"><td colspan="9" data-testid="stress-coverage-summary">{summary}</td></tr>
        {:else if rows.length}
          {#each rows as row}
            <tr class:selected={selected?.episodeId === row.episodeId} title={row.note ?? row.description}>
              <td>
                <button
                  type="button"
                  class="row-select"
                  aria-pressed={selected?.episodeId === row.episodeId}
                  on:click={() => (selectedEpisodeId = row.episodeId)}
                >{row.label}</button>
              </td>
              <td>{row.kindLabel}</td>
              <td>{row.window}</td>
              <td class={row.bookReturn == null ? "absent" : row.bookReturn >= 0 ? "positive" : "negative"}>{row.bookReturn == null ? (row.status === "unavailable" ? "No history" : "N/A") : pct(row.bookReturn)}</td>
              <td class:absent={pct(row.benchmarkReturn) === "N/A"}>{pct(row.benchmarkReturn)}</td>
              <td class={row.activeReturn == null ? "absent" : row.activeReturn >= 0 ? "positive" : "negative"}>{pct(row.activeReturn)}</td>
              <td class:absent={pct(row.maxDrawdown) === "N/A"}>{pct(row.maxDrawdown)}</td>
              <td class:absent={pct(row.worstDay) === "N/A"}>{pct(row.worstDay)}</td>
              <td class:warning={row.coverage != null && row.coverage < 1} class:absent={pct(row.coverage, 0) === "N/A"}>{pct(row.coverage, 0)}</td>
            </tr>
          {/each}
        {:else}
          <tr class="empty-row"><td colspan="9">{state === "loading" ? "Loading…" : "Compute risk, then open Scenarios to replay the episodes."}</td></tr>
        {/if}
      </tbody>
    </table>
  </article>
{/snippet}

{#snippet StressLegTable(rows: StressLegRow[], selected: StressEpisodeRow | null)}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">Position Impact<span>{selected ? `${selected.label} · ${selected.window}` : "No episode"}</span></header>
    <table class="data-table is-nowrap">
      <!-- Con patas compensadas el reparto es del P&L bruto, no de un neto ≈ 0 (GUA-20261027-6). -->
      <thead><tr><th>Position</th><th>Weight</th><th>Episode return</th><th>P&L</th><th title={selected?.contributionBasis === "gross" ? "Legs offset: share of the gross leg P&L (sum of absolute leg P&L), not of the near-zero net result." : "Share of the book result."}>{selected?.contributionBasis === "gross" ? "Share of gross P&L" : "Share of result"}</th><th>Status</th></tr></thead>
      <tbody>
        {#if rows.length}
          {#each rows as row}
            <tr title={row.note ?? ""}>
              <td>{row.symbol}</td>
              <td>{pct(row.weight)}</td>
              <td class={row.episodeReturn == null ? "absent" : row.episodeReturn >= 0 ? "positive" : "negative"}>{pct(row.episodeReturn)}</td>
              <td class={row.pnl == null ? "absent" : row.pnl >= 0 ? "positive" : "negative"}>{currency(row.pnl)}</td>
              <td class:absent={pct(row.contributionShare) === "N/A"}>{pct(row.contributionShare)}</td>
              <td class:warning={row.status !== "covered"}>{row.status === "covered" ? "Covered" : "No history"}</td>
            </tr>
          {/each}
        {:else}
          <tr class="empty-row"><td colspan="6">No position results for this episode.</td></tr>
        {/if}
      </tbody>
    </table>
  </article>
{/snippet}

{#snippet CandidateTable(rows: CandidateAllocationRow[])}
  <article class="panel is-flush table-panel">
    <header class="panel-title table-panel-header">Candidate Allocation<span>{rows.length} rows</span></header>
    <table class="data-table is-nowrap">
      <thead><tr><th>Symbol</th><th>Current weight</th><th>Proposed weight</th><th>Delta</th><th>Current risk</th><th>Proposed risk</th><th>Constraint</th></tr></thead>
      <tbody>{#each rows as row}<tr><td>{row.symbol}</td><td class:absent={pct(row.currentWeight) === "N/A"}>{pct(row.currentWeight)}</td><td class:absent={pct(row.proposedWeight) === "N/A"}>{pct(row.proposedWeight)}</td><td class={row.delta == null ? "" : row.delta >= 0 ? "positive" : "negative"}>{pct(row.delta)}</td><td class:absent={pct(row.currentRiskContribution) === "N/A"}>{pct(row.currentRiskContribution)}</td><td class:absent={pct(row.proposedRiskContribution) === "N/A"}>{pct(row.proposedRiskContribution)}</td><td>{row.constraintFlag}</td></tr>{/each}</tbody>
    </table>
  </article>
{/snippet}

{#snippet DependencyNetwork(network: RiskDependencyNetwork | null)}
  <div class="dependency-network" bind:clientWidth={dependencyW} bind:clientHeight={dependencyH}>
    {#if network?.nodes?.length && dependencyW > 0 && dependencyH > 0}
      {@const graphH = Math.max(260, dependencyH - 27)}
      {@const nodes = buildDependencyLayout(network, dependencyW, graphH)}
      {@const bySymbol = new Map(nodes.map((node) => [node.symbol, node]))}
      {@const hoveredNode = hoveredDependencySymbol ? bySymbol.get(hoveredDependencySymbol) ?? null : null}
      <div class="dependency-controls" aria-label="Dependency graph controls">
        <button type="button" title="Zoom in" aria-label="Zoom in" on:click={() => zoomDependency(1.2)}>+</button>
        <button type="button" title="Zoom out" aria-label="Zoom out" on:click={() => zoomDependency(0.84)}>-</button>
        <button type="button" title="Reset view" aria-label="Reset view" on:click={resetDependencyViewport}>1:1</button>
      </div>
      <svg
        class:dragging={dependencyDrag != null}
        width={dependencyW}
        height={graphH}
        role="application"
        aria-label="Sparse dependency network"
        on:wheel={(event) => {
          event.preventDefault();
          handleDependencyWheel(event, graphH);
        }}
        on:pointerdown={startDependencyPan}
        on:pointermove={moveDependencyPan}
        on:pointerup={endDependencyPan}
        on:pointercancel={endDependencyPan}
      >
        <g
          class="dependency-viewport"
          transform={`translate(${dependencyW / 2 + dependencyPanX},${graphH / 2 + dependencyPanY}) scale(${dependencyZoom}) translate(${-dependencyW / 2},${-graphH / 2})`}
        >
          {#each network.edges as edge}
            {@const source = bySymbol.get(edge.source)}
            {@const target = bySymbol.get(edge.target)}
            {#if source && target}
              <line
                class="dependency-edge"
                class:negative={edge.sign < 0}
                class:highlighted={hoveredDependencySymbol === edge.source || hoveredDependencySymbol === edge.target}
                x1={source.x}
                y1={source.y}
                x2={target.x}
                y2={target.y}
                stroke-width={Math.max(0.7, Math.min(3.2, edge.strength * 9))}
              />
            {/if}
          {/each}
          {#each nodes as node}
            <g
              class="dependency-node"
              class:portfolio={node.is_portfolio}
              class:muted={hoveredDependencySymbol != null && hoveredDependencySymbol !== node.symbol}
              transform={`translate(${node.x},${node.y})`}
              role="button"
              tabindex="0"
              aria-label={`${node.symbol}: cluster ${node.cluster_id + 1}, weight ${pct(node.portfolio_weight)}, centrality ${fmt(node.centrality, 2)}`}
              on:mouseenter={() => (hoveredDependencySymbol = node.symbol)}
              on:mouseleave={() => (hoveredDependencySymbol = null)}
              on:focus={() => (hoveredDependencySymbol = node.symbol)}
              on:blur={() => (hoveredDependencySymbol = null)}
            >
              {#if node.is_portfolio}
                <circle class="dependency-halo" r={node.r + 4.5} />
              {/if}
              <circle
                class="dependency-dot"
                r={node.r}
                style={`fill:${clusterColor(node.cluster_id, node.is_portfolio ? 0.95 : 0.62)}; stroke:${node.is_portfolio ? "var(--text-0)" : clusterColor(node.cluster_id, 0.85)};`}
              />
              {#if node.is_portfolio || node.centrality >= 0.7}
                <text y={-(node.r + 5)} text-anchor="middle">{node.symbol}</text>
              {/if}
            </g>
          {/each}
        </g>
      </svg>
      <div class="dependency-meta">
        <span>{network.universe_size} nodes</span>
        <span>{network.edges.length} links</span>
        <span>{network.clusters.length} clusters</span>
        <span>{network.observation_count} obs</span>
        <span>{dependencyZoom.toFixed(2)}x</span>
        <span>{network.methodology ?? "Dependency graph"}</span>
      </div>
      {#if hoveredNode}
        {@const tooltipX = dependencyW / 2 + dependencyPanX + dependencyZoom * (hoveredNode.x - dependencyW / 2)}
        {@const tooltipY = graphH / 2 + dependencyPanY + dependencyZoom * (hoveredNode.y - graphH / 2)}
        <div
          class="dependency-tooltip"
          style={`left:${Math.min(tooltipX + 12, dependencyW - 180)}px; top:${Math.max(tooltipY - 8, 8)}px;`}
        >
          <strong>{hoveredNode.symbol}</strong>
          <span><em>Cluster</em> {hoveredNode.cluster_id + 1}</span>
          <span><em>Weight</em> {pct(hoveredNode.portfolio_weight)}</span>
          <span><em>Vol</em> {pct(hoveredNode.annual_vol)}</span>
          <span><em>Degree</em> {hoveredNode.degree}</span>
          <span><em>Strength</em> {fmt(hoveredNode.strength, 2)}</span>
        </div>
      {/if}
    {:else}
      <div class="frontier-empty">Run risk with usable equity histories to populate the dependency network.</div>
    {/if}
  </div>
{/snippet}

{#snippet CorrelationHeatmap(matrix: RiskCorrelationMatrixView)}
  {@const assets = matrix.assets.slice(0, 10)}
  {@const values = new Map(matrix.cells.map((cell) => [`${cell.row}|${cell.column}`, cell.correlation]))}
  {#if assets.length >= 2}
    <div class="heatmap" style={`grid-template-columns:minmax(4.2rem,0.85fr) repeat(${assets.length}, minmax(2.8rem,1fr));`}>
      <div class="heatmap-corner"></div>
      {#each assets as asset}
        <div class="heatmap-label top" title={asset.key}>{asset.label}</div>
      {/each}
      {#each assets as row}
        <div class="heatmap-label side" title={row.key}>{row.label}</div>
        {#each assets as col}
          {@const value = row.key === col.key ? 1 : (values.get(`${row.key}|${col.key}`) ?? values.get(`${col.key}|${row.key}`) ?? null)}
          <div
            class="heatmap-cell"
            class:diag={row.key === col.key}
            style={`background:${corrColor(value)}; color:${corrTextColor(value)};`}
            title={value == null ? `${row.label} / ${col.label}: unavailable` : `${row.label} / ${col.label}: ${value.toFixed(3)}`}
          >
            {value == null ? "—" : value.toFixed(2)}
          </div>
        {/each}
      {/each}
    </div>
    <div class="heatmap-scale">
      <span class="scale-end">−1</span>
      <div class="scale-track">
        {#each Array(21) as _, i}
          <span class="scale-step" style={`background:${corrColor((i - 10) / 10)};`}></span>
        {/each}
      </div>
      <span class="scale-end">+1</span>
      <span class="scale-note">closer to +1 = redder · negative = green</span>
    </div>
  {:else}
    <div class="frontier-empty">Run a risk pass with at least two covered assets to populate the correlation heatmap.</div>
  {/if}
{/snippet}

{#snippet StressCompare(values: { normal: number | null; stress: number | null; delta: number | null })}
  <div class="stress-compare">
    <div class="sc-row">
      <span class="sc-lbl">Normal</span>
      <div class="sc-track"><div class="sc-fill" style={`width:${values.normal != null ? Math.abs(values.normal) * 100 : 0}%; background:${corrColor(values.normal)};`}></div></div>
      <strong class="sc-val" class:absent={fmt(values.normal, 2) === "N/A"}>{fmt(values.normal, 2)}</strong>
    </div>
    <div class="sc-row">
      <span class="sc-lbl">Stress</span>
      <div class="sc-track"><div class="sc-fill" style={`width:${values.stress != null ? Math.abs(values.stress) * 100 : 0}%; background:${corrColor(values.stress)};`}></div></div>
      <strong class="sc-val" class:absent={fmt(values.stress, 2) === "N/A"}>{fmt(values.stress, 2)}</strong>
    </div>
    <div class="sc-delta">
      <span>Δ Stress</span>
      <strong class={values.delta != null && values.delta >= 0 ? "negative" : "positive"}>{values.delta == null ? "N/A" : (values.delta >= 0 ? "+" : "") + fmt(values.delta, 2)}</strong>
    </div>
  </div>
{/snippet}

{#snippet FrontierChart(plot: FrontierPlotModel, emptyMessage: string | null)}
  <div class="frontier" bind:clientWidth={frontierW} bind:clientHeight={frontierH}>
    {#if plot.points.length && frontierW > 0 && frontierH > 0}
      {@const plotW = Math.max(frontierW - FRONTIER_PAD.l - FRONTIER_PAD.r, 1)}
      {@const plotH = Math.max(frontierH - FRONTIER_PAD.t - FRONTIER_PAD.b, 1)}
      {@const pixelPoints = plot.points.map((p, idx) => ({
        ...p,
        idx,
        px: FRONTIER_PAD.l + (p.x / 100) * plotW,
        py: FRONTIER_PAD.t + (p.y / 100) * plotH,
      }))}
      {@const cachedEquityFrontierPx = pixelPoints
        .filter((p) => p.kind === "cached_equity_frontier")
        .sort((a, b) => a.annualVol - b.annualVol)}
      {@const cachedEquityFrontierLine = smoothSvgPath(cachedEquityFrontierPx)}
      {@const portfolioFrontierPx = pixelPoints
        .filter((p) => p.kind === "frontier")
        .sort((a, b) => a.annualVol - b.annualVol)}
      {@const portfolioFrontierLine = frontierEnvelopePath(portfolioFrontierPx)}
      {@const portfolioAssetPx = pixelPoints.filter((p) => p.kind === "asset" && !p.clipped)}
      {@const cachedAssetPx = pixelPoints.filter((p) => p.kind === "cached_equity_asset" && !p.clipped && !isHiddenReferenceAsset(p))}
      {@const namedMarkerPx = pixelPoints.filter((p) => ["current", "candidate", "risk_free"].includes(p.kind))}
      {@const minVolFrontierPt = cachedEquityFrontierPx.length
        ? cachedEquityFrontierPx.reduce((a, b) => (a.annualVol <= b.annualVol ? a : b))
        : null}
      {@const maxSharpeFrontierPt = cachedEquityFrontierPx.length
        ? cachedEquityFrontierPx.reduce((a, b) => ((a.sharpe ?? -Infinity) >= (b.sharpe ?? -Infinity) ? a : b))
        : null}
      {@const specialFrontierMarkers = [
        ...(minVolFrontierPt ? [{ ...minVolFrontierPt, label: "Min Vol", markerKind: "min-vol" }] : []),
        ...(maxSharpeFrontierPt && maxSharpeFrontierPt.idx !== minVolFrontierPt?.idx
          ? [{ ...maxSharpeFrontierPt, label: "Max Sharpe", markerKind: "max-sharpe" }]
          : []),
      ]}
      {@const specialFrontierIdxs = new Set(
        [minVolFrontierPt?.idx, maxSharpeFrontierPt?.idx].filter((n): n is number => n != null)
      )}
      {@const assetSharpes = cachedAssetPx
        .map((p) => p.sharpe)
        .filter((s): s is number => Number.isFinite(s))}
      {@const sharpeMin = assetSharpes.length ? Math.min(...assetSharpes) : 0}
      {@const sharpeRange = Math.max((assetSharpes.length ? Math.max(...assetSharpes) : 1) - sharpeMin, 0.001)}
      {@const rfPt = pixelPoints.find((p) => p.kind === "risk_free") ?? null}
      {@const portfolioMaxSharpePt = namedMarkerPx.find((p) => p.kind === "candidate" && p.label === "Max Sharpe") ?? null}
      {@const cmlCoords = (() => {
        const tangencyPt = portfolioMaxSharpePt ?? maxSharpeFrontierPt;
        if (!rfPt || !tangencyPt) return null;
        const dVol = tangencyPt.annualVol - rfPt.annualVol;
        if (dVol <= 0) return null;
        const slope = (tangencyPt.annualReturn - rfPt.annualReturn) / dVol;
        const yRange = Math.max(plot.yMax - plot.yMin, 1e-9);
        const endReturn = rfPt.annualReturn + slope * (plot.xMax - rfPt.annualVol);
        return {
          x1: rfPt.px, y1: rfPt.py,
          x2: FRONTIER_PAD.l + plotW,
          y2: FRONTIER_PAD.t + (1 - (endReturn - plot.yMin) / yRange) * plotH,
        };
      })()}
      {@const zeroReturnY = plot.yMin < 0 && plot.yMax > 0
        ? FRONTIER_PAD.t + (1 - (0 - plot.yMin) / Math.max(plot.yMax - plot.yMin, 1e-9)) * plotH
        : null}
      {@const hovered = hoveredFrontierIdx != null ? pixelPoints[hoveredFrontierIdx] ?? null : null}
      <svg width={frontierW} height={frontierH} aria-label="Efficient frontier risk return chart">
        <defs>
          <clipPath id="fp-clip">
            <rect x={FRONTIER_PAD.l} y={FRONTIER_PAD.t} width={plotW} height={plotH} />
          </clipPath>
        </defs>
        {#if zeroReturnY != null}
          <line class="zero-return-line"
            x1={FRONTIER_PAD.l} y1={zeroReturnY}
            x2={frontierW - FRONTIER_PAD.r} y2={zeroReturnY} />
        {/if}
        <line class="axis" x1={FRONTIER_PAD.l} y1={frontierH - FRONTIER_PAD.b} x2={frontierW - FRONTIER_PAD.r} y2={frontierH - FRONTIER_PAD.b} />
        <line class="axis" x1={FRONTIER_PAD.l} y1={FRONTIER_PAD.t} x2={FRONTIER_PAD.l} y2={frontierH - FRONTIER_PAD.b} />
        <g clip-path="url(#fp-clip)">
          {#if cmlCoords}
            <line class="cml-line"
              x1={cmlCoords.x1} y1={cmlCoords.y1}
              x2={cmlCoords.x2} y2={cmlCoords.y2} />
          {/if}
          {#if cachedEquityFrontierLine}
            <path class="cached-equity-frontier-line" d={cachedEquityFrontierLine} />
          {/if}
          {#if portfolioFrontierLine}
            <path class="frontier-line" d={portfolioFrontierLine} />
          {/if}
          {#each portfolioAssetPx as p}
            <circle
              class="frontier-marker-dot asset"
              class:hovered={hoveredFrontierIdx === p.idx}
              cx={p.px} cy={p.py}
              r={hoveredFrontierIdx === p.idx ? 4.8 : 3}
              role="button" tabindex="0"
              aria-label={`${p.label}: vol ${pct(p.annualVol)}, return ${pct(p.annualReturn)}, Sharpe ${fmt(p.sharpe, 2)}`}
              on:mouseenter={() => (hoveredFrontierIdx = p.idx)}
              on:mouseleave={() => (hoveredFrontierIdx = null)}
              on:focus={() => (hoveredFrontierIdx = p.idx)}
              on:blur={() => (hoveredFrontierIdx = null)}
            />
          {/each}
          {#each cachedAssetPx as p}
            <circle
              class="frontier-marker-dot cached_equity_asset"
              class:hovered={hoveredFrontierIdx === p.idx}
              cx={p.px} cy={p.py}
              r={hoveredFrontierIdx === p.idx ? 4.4 : 2.7}
              style="fill:{viridisColor(((p.sharpe ?? sharpeMin) - sharpeMin) / sharpeRange)};stroke:none;opacity:{hoveredFrontierIdx === p.idx ? 0.9 : 0.65};"
              role="button" tabindex="0"
              aria-label={`${p.label}: vol ${pct(p.annualVol)}, return ${pct(p.annualReturn)}, Sharpe ${fmt(p.sharpe, 2)}`}
              on:mouseenter={() => (hoveredFrontierIdx = p.idx)}
              on:mouseleave={() => (hoveredFrontierIdx = null)}
              on:focus={() => (hoveredFrontierIdx = p.idx)}
              on:blur={() => (hoveredFrontierIdx = null)}
            />
          {/each}
          {#each namedMarkerPx as p}
            <circle
              class={`frontier-marker-dot ${p.kind}`}
              class:hovered={hoveredFrontierIdx === p.idx}
              cx={p.px} cy={p.py}
              r={p.kind === "risk_free" ? (hoveredFrontierIdx === p.idx ? 6.5 : 5) : (hoveredFrontierIdx === p.idx ? 7 : 5.8)}
              role="button" tabindex="0"
              aria-label={`${p.label}: vol ${pct(p.annualVol)}, return ${pct(p.annualReturn)}, Sharpe ${fmt(p.sharpe, 2)}`}
              on:mouseenter={() => (hoveredFrontierIdx = p.idx)}
              on:mouseleave={() => (hoveredFrontierIdx = null)}
              on:focus={() => (hoveredFrontierIdx = p.idx)}
              on:blur={() => (hoveredFrontierIdx = null)}
            />
          {/each}
          {#each specialFrontierMarkers as p}
            <circle
              class={`frontier-marker-dot special-frontier ${p.markerKind}`}
              class:hovered={hoveredFrontierIdx === p.idx}
              cx={p.px} cy={p.py}
              r={hoveredFrontierIdx === p.idx ? 6.5 : 5}
              role="button" tabindex="0"
              aria-label={`${p.label}: vol ${pct(p.annualVol)}, return ${pct(p.annualReturn)}, Sharpe ${fmt(p.sharpe, 2)}`}
              on:mouseenter={() => (hoveredFrontierIdx = p.idx)}
              on:mouseleave={() => (hoveredFrontierIdx = null)}
              on:focus={() => (hoveredFrontierIdx = p.idx)}
              on:blur={() => (hoveredFrontierIdx = null)}
            />
          {/each}
        </g>
      </svg>

      <div class="frontier-label-layer">
        {#if hovered && (["current", "candidate", "risk_free"].includes(hovered.kind) || specialFrontierIdxs.has(hovered.idx))}
          <span
            class={`frontier-label ${hovered.kind}`}
            style={`left:${hovered.px}px; top:${hovered.py - 14}px;`}
          >{hovered.label}</span>
        {/if}
      </div>

      <span class="axis-label x-min">Vol {pct(plot.xMin)}</span>
      <span class="axis-label x-max" class:absent={pct(plot.xMax) === "N/A"}>{pct(plot.xMax)}</span>
      <span class="axis-label y-min" class:absent={pct(plot.yMin) === "N/A"}>{pct(plot.yMin)}</span>
      <span class="axis-label y-max">Ret {pct(plot.yMax)}</span>

      {#if hovered}
        <div
          class="frontier-tooltip"
          style={`left:${Math.min(hovered.px + 12, frontierW - 180)}px; top:${Math.max(hovered.py - 4, 8)}px;`}
        >
          <strong>{hovered.label}</strong>
          <span><em>Vol</em> {pct(hovered.annualVol)}</span>
          <span><em>Return</em> {pct(hovered.annualReturn)}</span>
          <span><em>Sharpe</em> {fmt(hovered.sharpe, 2)}</span>
          {#if hovered.historyRows}
            <span><em>Rows</em> {hovered.historyRows}</span>
          {/if}
          {#if hovered.historyStart && hovered.historyEnd}
            <span><em>Window</em> {hovered.historyStart} - {hovered.historyEnd}</span>
          {/if}
          {#if hovered.sourceProvider}
            <span><em>Source</em> {hovered.sourceProvider}</span>
          {/if}
        </div>
      {/if}
    {:else if plot.points.length}
      <!-- waiting for measurement -->
    {:else}
      <div class="frontier-empty">{emptyMessage ?? "Run a risk computation to populate the efficient frontier."}</div>
    {/if}
  </div>
{/snippet}

<style>
  /* I4c: la acción de adjuntar se alinea al final de la fila del título. */
  .header-attach {
    margin-left: auto;
    align-self: center;
  }

  .analysis-window {
    margin: var(--space-2) 0 0;
    color: var(--text-2);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
    letter-spacing: 0;
  }

  .source-pending {
    margin: var(--space-2) 0 0;
    color: var(--warning);
    font-family: var(--font-num);
    font-size: var(--text-2xs);
    letter-spacing: 0;
  }

  .view,
  .mode-shell,
  .two-col,
  .list {
    display: grid;
    gap: var(--space-4);
  }


  .controls-card { padding: var(--space-4) var(--space-5); }

  .two-col { grid-template-columns: repeat(2, minmax(0, 1fr)); }

  /* ── Mode bar ── */

  /* ── Controls bar ── */
  .controls-bar {
    display: flex;
    gap: var(--space-3);
    flex-wrap: wrap;
    align-items: flex-end;
  }

  .actions {
    margin-left: auto;
    display: flex;
    gap: var(--space-3);
    align-items: flex-end;
    padding-left: var(--space-4);
    border-left: 1px solid var(--divider);
    align-self: stretch;
  }

  .actions .action-btn { align-self: flex-end; }

  .control {
    display: grid;
    gap: var(--space-1);
    min-width: 4.5rem;
    flex: 1 1 4.5rem;
  }

  .control:has(input) { flex: 1 1 5rem; min-width: 5rem; }
  .source-control { flex: 1 1 16rem; min-width: 14rem; }

  .control > span {
    color: var(--text-2);
    text-transform: var(--label-case);
    letter-spacing: 0;
    font-size: var(--text-xs);
    font-weight: 500;
  }

  /* ── Inputs / buttons ──
     Fields are .form-control and the action buttons .btn from primitives.css
     (the main one adds .is-primary), both at the view's 12px; the buttons
     take the interface font. The row selectors and dependency zoom controls
     are plain buttons styled where they are used. */
  input,
  select,
  .action-btn {
    font: inherit;
    font-size: var(--text-sm);
  }

  /* Risk's action buttons read as uppercase commands with an accent hover. */
  .action-btn {
    font-family: var(--font-ui);
    text-transform: var(--label-case);
    letter-spacing: 0;
    font-weight: 600;
    padding: 0 var(--space-5);
  }
  .action-btn:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
  .action-btn.is-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 18%, transparent); }

  /* ── Panel headers ──
     The 26px row is .panel-title from primitives.css. Table panels keep their
     row count in a plain span that stays uppercase, unlike .header-meta. */
  .table-panel-header span { color: var(--text-2); font-weight: 400; font-size: var(--text-xs); }

  /* Chart, heatmap, table panels (.panel.is-flush): edge-to-edge content
     under the 30px .panel-title */
  .table-panel { overflow: auto; }
  .chart-panel { gap: 0; }

  /* ── Tables ──
     Cells, header, hover, the selected episode and empty rows come from
     .data-table.is-nowrap in primitives.css. */

  /* ── Lists ── */
  .list-panel { padding: 0; }
  .list-panel .list { padding: var(--space-4) var(--space-5); gap: var(--space-3); }
  .list p {
    margin: 0;
    color: var(--text-1);
    font-size: var(--text-sm);
    line-height: 1.4;
  }
  .list-panel > p.muted { padding: var(--space-4) var(--space-5); }

  p { margin: 0; }
  .muted { color: var(--text-2); font-size: var(--text-xs); line-height: 1.35; }
  .positive { color: var(--positive); }
  .negative { color: var(--negative); }
  .warning { color: var(--warning); }

  .dependency-panel { padding: 0; }
  .dependency-network {
    min-height: 420px;
    position: relative;
    overflow: hidden;
  }
  .dependency-network > svg {
    display: block;
    width: 100%;
    height: calc(100% - 27px);
    min-height: 390px;
    cursor: grab;
    touch-action: none;
    user-select: none;
  }
  .dependency-network > svg.dragging { cursor: grabbing; }
  .dependency-controls {
    position: absolute;
    z-index: 2;
    top: 0.45rem;
    right: 0.5rem;
    display: flex;
    align-items: center;
    gap: var(--space-1);
    background: var(--tint);
    padding: var(--space-1);
    border-radius: var(--panel-radius);
  }
  .dependency-controls button {
    width: 28px;
    height: 25px;
    border: 0;
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text-1);
    font-size: var(--text-xs);
    line-height: 1;
    cursor: pointer;
  }
  .dependency-controls button:last-child {
    width: 34px;
    font-size: var(--text-2xs);
  }
  .dependency-controls button:hover,
  .dependency-controls button:focus-visible {
    background: var(--hover-bg);
    color: var(--text-0);
  }
  .dependency-edge {
    stroke: var(--chart-primary);
    stroke-opacity: 0.2;
    vector-effect: non-scaling-stroke;
  }
  .dependency-edge.negative {
    stroke: var(--positive);
    stroke-dasharray: 3 3;
  }
  .dependency-edge.highlighted { stroke-opacity: 0.72; }
  .dependency-node { cursor: pointer; }
  .dependency-node.muted { opacity: 0.38; }
  .dependency-dot { stroke-width: 1.1; }
  .dependency-node.portfolio .dependency-dot { stroke-width: 1.8; }
  .dependency-halo {
    fill: none;
    stroke: var(--text-0);
    stroke-opacity: 0.22;
    stroke-width: 1.2;
  }
  .dependency-node text {
    fill: var(--text-1);
    font-size: var(--text-2xs);
    font-weight: 600;
    paint-order: stroke;
    stroke: var(--bg-0);
    stroke-width: 2px;
    pointer-events: none;
  }
  .dependency-node.portfolio text { fill: var(--text-0); }
  .dependency-meta {
    min-height: 27px;
    display: flex;
    align-items: center;
    gap: var(--space-5);
    padding: var(--space-2) var(--space-5);
    border-top: 1px solid var(--divider);
    color: var(--text-2);
    font-size: var(--text-2xs);
    white-space: nowrap;
    overflow: hidden;
  }
  .dependency-meta span:not(:last-child) { color: var(--text-1); }
  .dependency-tooltip {
    position: absolute;
    pointer-events: none;
    background: var(--surface-0);
    border: 1px solid var(--panel-border);
    padding: var(--space-3) var(--space-4);
    display: grid;
    gap: var(--space-1);
    min-width: 150px;
    font-size: var(--text-xs);
    z-index: 2;
    border-radius: var(--overlay-radius);
    box-shadow: var(--overlay-shadow);
  }
  .dependency-tooltip strong {
    color: var(--text-0);
    font-size: var(--text-sm);
    font-weight: 600;
  }
  .dependency-tooltip span {
    color: var(--text-1);
    display: flex;
    justify-content: space-between;
    gap: var(--space-5);
  }
  .dependency-tooltip em {
    color: var(--text-2);
    font-style: normal;
    text-transform: var(--label-case);
    font-size: var(--text-xs);
    letter-spacing: 0;
  }

  /* ── Heatmap ── */
  .heatmap {
    display: grid;
  }
  .heatmap div {
    min-height: 2rem;
    display: grid;
    place-items: center;
    border-right: 1px solid var(--divider);
    border-bottom: 1px solid var(--divider);
    color: var(--text-2);
    font-size: var(--text-xs);
  }
  .heatmap-label,
  .heatmap-corner {
    color: var(--text-2);
    background: var(--surface-0);
    font-size: var(--text-2xs);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    padding: 0 var(--space-3);
  }
  .heatmap-label.side {
    justify-items: start;
  }
  .heatmap-cell {
    color: var(--text-1);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum";
  }
  .heatmap-cell.diag { font-weight: 600; }

  .heatmap-scale {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-5);
    border-top: 1px solid var(--divider);
    font-size: var(--text-2xs);
    color: var(--text-2);
  }
  .heatmap-scale .scale-end { font-variant-numeric: tabular-nums; }
  .scale-track {
    display: flex;
    flex: 0 1 220px;
    height: 8px;
    border: 1px solid var(--divider);
  }
  .scale-step { flex: 1; }
  .scale-note { margin-left: auto; color: var(--text-2); }

  /* ── Stress compare ── */
  .stress-compare {
    display: grid;
    gap: var(--space-4);
    padding: var(--space-5) var(--space-5);
  }
  .sc-row {
    display: grid;
    grid-template-columns: 4.2rem minmax(0, 1fr) 3rem;
    align-items: center;
    gap: var(--space-5);
  }
  .sc-lbl {
    color: var(--text-2);
    font-size: var(--text-xs);
    text-transform: var(--label-case);
    letter-spacing: 0;
  }
  .sc-track {
    height: 0.6rem;
    background: var(--panel-strong);
    overflow: hidden;
  }
  .sc-fill { height: 100%; transition: width 200ms ease; }
  .sc-val {
    color: var(--text-0);
    font-size: var(--text-base);
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    text-align: right;
  }
  .sc-delta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: var(--space-4);
    border-top: 1px solid var(--divider);
    font-size: var(--text-xs);
    color: var(--text-2);
    text-transform: var(--label-case);
    letter-spacing: 0;
  }
  .sc-delta strong {
    font-variant-numeric: tabular-nums;
    font-size: var(--text-sm);
    font-weight: 600;
    text-transform: none;
  }

  /* ── Frontier chart ── */
  .frontier {
    min-height: 320px;
    position: relative;
    overflow: hidden;
  }
  .frontier > svg {
    display: block;
    width: 100%;
    height: 100%;
  }
  .frontier-label-layer {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }
  .axis {
    stroke: var(--divider);
    stroke-width: 1;
    shape-rendering: crispEdges;
  }
  .frontier-line {
    fill: none;
    stroke: var(--chart-primary);
    stroke-width: 2.2;
    opacity: 0.96;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .universe-frontier-line {
    fill: none;
    stroke: var(--chart-secondary);
    stroke-width: 1.35;
    stroke-dasharray: 5 4;
    display: none;
  }
  .cached-equity-frontier-line {
    fill: none;
    stroke: var(--text-2);
    stroke-width: 1.1;
    stroke-dasharray: 3 4;
    opacity: 0.42;
  }
  .cml-line {
    fill: none;
    stroke: var(--positive);
    stroke-width: 1.1;
    stroke-dasharray: 4 5;
    opacity: 0.55;
  }
  .zero-return-line {
    stroke: var(--text-2);
    stroke-width: 1;
    stroke-dasharray: 2 4;
    opacity: 0.35;
    shape-rendering: crispEdges;
  }
  .frontier-dot {
    fill: var(--chart-primary);
    fill-opacity: 0.85;
    stroke: var(--bg-0);
    stroke-width: 1;
    cursor: pointer;
    transition: r 120ms ease, fill-opacity 120ms ease;
  }
  .frontier-dot.hovered { fill-opacity: 1; }
  .frontier-marker-dot {
    fill: var(--bg-0);
    stroke-width: 2;
    cursor: pointer;
    transition: r 120ms ease;
  }
  .frontier-marker-dot.candidate { stroke: var(--chart-primary); fill: var(--chart-primary); stroke-width: 1.2; }
  .frontier-marker-dot.current { stroke: var(--chart-secondary); fill: var(--chart-secondary); }
  .frontier-marker-dot.asset { stroke: var(--chart-primary); fill: var(--chart-primary); stroke-width: 1.2; opacity: 0.72; }
  .frontier-marker-dot.universe_asset { display: none; }
  .frontier-marker-dot.universe_candidate { display: none; }
  .frontier-marker-dot.cached_equity_asset { cursor: pointer; }
  .frontier-marker-dot.special-frontier { fill: var(--bg-0); stroke: var(--chart-primary); stroke-width: 2; }
  .frontier-marker-dot.special-frontier.max-sharpe { stroke: var(--positive); }
  .frontier-marker-dot.cached_equity_candidate { display: none; }
  .frontier-marker-dot.risk_free { stroke: var(--positive); fill: var(--positive); }
  .frontier-label {
    position: absolute;
    padding: var(--space-1) var(--space-2);
    font-size: var(--text-2xs);
    font-weight: 600;
    letter-spacing: 0;
    transform: translate(-50%, -100%);
    white-space: nowrap;
    pointer-events: none;
    background: var(--tint);
    border-radius: var(--radius-control);
  }
  .frontier-label.current { color: var(--text-1); }
  .frontier-label.candidate { color: var(--chart-primary); }
  .frontier-label.universe_candidate { color: var(--positive); }
  .frontier-label.cached_equity_candidate { color: var(--text-1); }
  .frontier-label.risk_free { color: var(--positive); }
  .frontier-label.cached_equity_frontier { color: var(--chart-primary); }

  .frontier-tooltip {
    position: absolute;
    pointer-events: none;
    background: var(--surface-0);
    border: 1px solid var(--panel-border);
    padding: var(--space-3) var(--space-4);
    display: grid;
    gap: var(--space-1);
    min-width: 150px;
    font-size: var(--text-xs);
    z-index: 2;
    border-radius: var(--overlay-radius);
    box-shadow: var(--overlay-shadow);
  }
  .frontier-tooltip strong { color: var(--text-0); font-size: var(--text-sm); font-weight: 600; }
  .frontier-tooltip span { color: var(--text-1); display: flex; justify-content: space-between; gap: var(--space-5); }
  .frontier-tooltip em { color: var(--text-2); font-style: normal; text-transform: var(--label-case); font-size: var(--text-xs); letter-spacing: 0; }

  .axis-label {
    position: absolute;
    color: var(--text-2);
    font-size: var(--text-2xs);
    pointer-events: none;
  }
  .axis-label.x-min { left: 38px; bottom: 8px; }
  .axis-label.x-max { right: 14px; bottom: 8px; }
  .axis-label.y-min { left: 4px; bottom: 28px; }
  .axis-label.y-max { left: 4px; top: 8px; }
  .frontier-empty {
    min-height: 320px;
    display: grid;
    place-items: center;
    color: var(--text-2);
    font-size: var(--text-xs);
    text-align: center;
    padding: var(--space-6);
  }

  /* Padding inside RankPanel (BarRankChart sits inside .panel default padding) */
  :global(.panel.rank-panel) { padding: 0; }
  :global(.panel.rank-panel) > :global(.chart) { padding: var(--space-4) var(--space-5); }

  @media (max-width: 1220px) {
    .workspace-grid, .two-col { grid-template-columns: 1fr; }
    .mode-kpi-row { flex-wrap: wrap; gap: var(--space-4); }
    .header-kpis { border-left: 0; padding-top: var(--space-2); border-top: 1px solid var(--divider); flex: 1 1 100%; }
  }

  @media (max-width: 760px) {
    .mode-bar { display: grid; grid-template-columns: repeat(3, 1fr); width: 100%; }
    .mode-bar button:nth-child(3) { border-right: 0; }
    .mode-bar button:nth-child(-n + 3) { border-bottom: 1px solid var(--panel-strong); }
    .control, input, select { width: 100%; }
    .actions { margin-left: 0; border-left: 0; padding-left: 0; flex: 1 1 100%; }
  }

  .row-select {
    padding: 0;
    border: 0;
    background: none;
    color: var(--text-0);
    font: inherit;
    font-family: var(--font-ui);
    text-align: left;
    cursor: pointer;
  }

  .row-select:hover,
  .row-select[aria-pressed="true"] {
    color: var(--accent);
  }

  .row-select:focus-visible {
    outline: 1px solid var(--focus-ring);
    outline-offset: 2px;
  }

  .regime-note {
    margin: 0;
    font-size: var(--text-xs);
  }
</style>
