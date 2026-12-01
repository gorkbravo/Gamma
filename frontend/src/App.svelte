<script lang="ts">
  import { onMount } from "svelte";
  import CopilotResearchCard from "./components/CopilotResearchCard.svelte";
  import GettingStartedDialog, { type GuideSection } from "./components/GettingStartedDialog.svelte";
  import LandingPage from "./components/LandingPage.svelte";
  import ReportProblemDialog from "./components/ReportProblemDialog.svelte";
  import BackendRestartOverlay from "./components/BackendRestartOverlay.svelte";
  import SetupWizard from "./components/SetupWizard.svelte";
  import Shell from "./components/Shell.svelte";
  import ViewErrorBoundary from "./components/ViewErrorBoundary.svelte";
  import StatusRail from "./components/StatusRail.svelte";
  import TabBar, { type TabBarItem } from "./components/TabBar.svelte";
  import { installExternalLinkHandler, openExternalUrl } from "./lib/external-links";
  import { matchesActionKeybinding, isEditableEventTarget } from "./lib/keybindings";
  import { openKeyBindingsWindow } from "./lib/keybindings-window";
  import {
    getModeByShortcutIndex,
    getOrderedWorkspaceTabs,
    getTabModes,
    getTabByShortcutIndex,
    getTabLabel,
    getWorkspaceHomeTab,
    isWorkspaceTab,
    type NavigationRouteMatch,
  } from "./lib/navigation";
  import { buildIvRequestFromResearch, buildRiskRequestFromResearch } from "./lib/workspace";
  import { createRiskHandoffController, sharedEquityFeedsRisk } from "./lib/risk-handoff";
  import {
    buildCopilotSourceHandoff,
    validatedExternalSourceUrl,
  } from "./lib/copilot-source-navigation";
  import RetainedWorkingEvidence from "./components/RetainedWorkingEvidence.svelte";
  import { resolveWorkingAnalysisTarget } from "./lib/copilot-workspace";
  import { openMaterializedResearchScript } from "./lib/stores/research-script";
  import { createAdaptivePoller, type AdaptivePoller } from "./lib/adaptive-poller";
  import { hydrateActiveWorkspace } from "./lib/shell/bootstrap";
  import { buildPromotePayload, findPromotedIdea } from "./lib/ideas";
  import {
    acknowledgeCriterion,
    activeIdea,
    addCriterion,
    addIdeaJournalEntry,
    createIdea,
    criteriaBusy,
    deleteIdea,
    ensureIdeaObservables,
    ensureIdeasLoaded,
    evaluateIdea,
    exportIdea,
    ideaList,
    ideaNotifications,
    ideaObservables,
    closeIdea,
    ideaAnalysisBusy,
    ideaAnalysisError,
    ideaSignalBusy,
    ideaSignalError,
    attachIdeaSignal,
    detachIdeaSignal,
    ideaOpenRequest,
    requestOpenIdea,
    ideaReviewStats,
    ideaSummaries,
    ideaTracking,
    ideaTrackingError,
    ideaTrackingLoading,
    ideasError,
    ideasLoading,
    loadIdea,
    loadIdeaNotifications,
    loadIdeaObservables,
    loadIdeaReview,
    loadIdeaIntraday,
    loadIdeaTracking,
    loadIdeas,
    loadMacroEventOptions,
    patchIdea,
    previewObservable,
    removeCriterion,
    selectedIdeaId,
    transitionIdea,
    unpinEvidence,
    updateCriterion,
    updateIdeaTracking,
    runIdeaRisk,
    runIdeaTest,
  } from "./lib/stores/ideas";
  import type { Idea, IdeaCriterionPayload } from "./lib/api/types";
  import IdeaNotificationCenter from "./components/IdeaNotificationCenter.svelte";
  import { markStartupBegin, markStartupUsable } from "./lib/request-metrics";
  import {
    loadPersistedWorkspaceState,
    persistedMode,
    persistWorkspaceState
  } from "./lib/shell/workspace-state";
  import {
    activeTab,
    analyzeStrategyLab,
    acceptResolvedStrategyLabHandoff,
    composeStrategyLab,
    composeStrategyLabPortfolio,
    validateStrategyLabPortfolio,
    reviveStrategyLabHandoff,
    clearStaleStrategyLabHandoffs,
    diagnostics,
    diagnosticsLog,
    clearPortfolioHistory,
    cancelIvSessionRequest,
    commoditiesWorkspace,
    activeCopilotArtifact,
    activeCopilotSession,
    copilotArtifacts,
    copilotArtifactSaveState,
    copilotLastSubmission,
    copilotOperatorPlan,
    copilotOperatorResult,
    copilotResearchPlan,
    copilotRunningSessionIds,
    copilotSessionCreateError,
    copilotSessionCreating,
    copilotSessions,
    copilotStorageStatus,
    copilotDiagnostics,
    copilotThreads,
    archiveCopilotSession,
    createCopilotArtifact,
    deleteCopilotArtifact,
    deleteCopilotSession,
    duplicateCopilotArtifact,
    exportCopilotArtifact,
    cryptoComparison,
    fundamentalsDcfSnapshots,
    fundamentalsDcfModel,
    fundamentalsFinancials,
    fundamentalsOverview,
    fundamentalsPeers,
    fundamentalsReference,
    fundamentalsReverseValuation,
    fundamentalsSearch,
    fundamentalsLoadWarnings,
    fundamentalsSearchState,
    cryptoFlowSummary,
    cryptoLiquidity,
    cryptoPriceHistory,
    cryptoSyntheticPortfolio,
    cryptoTokenDetail,
    cryptoWorkspace,
    clearCryptoSyntheticPortfolio,
    computeRisk,
    confirmCopilotMutation,
    discardCopilotWorkingAnalysis,
    forceAccountSubscribe,
    ivSurface,
    ivError,
    ivUnderlyingHistory,
    ivSession,
    lastError,
    loadDiagnostics,
    loadProviderUsage,
    loadIvSession,
    loadIvSurface,
    stopIvSession,
    loadFundamentalsSearch,
    materializeCopilotWorkingAnalysis,
    loadResearchOverview,
    loadSitrepIndicesOverview,
    loadSitrepWorkspace,
    loadSitrepFollowUps,
    toggleSitrepFollowUpItem,
    updateSitrepFollowUpItem,
    dismissSitrepFollowUpItem,
    sitrepFollowUps,
    sitrepWorkspaceMeta,
    loadSavedResearch,
    macroContext,
    loadMacroSeriesHistory,
    loadMacroWorkspace,
    loadCommoditiesWorkspace,
    requestCommodityInstrument,
    loadMaritimeWorkspace,
    loadNewsFeed,
    loadPortfolioPerformance,
    loading,
    loadPortfolioSnapshot,
    loadActiveCopilotSession,
    loadCopilotMemos,
    loadCopilotStorageStatus,
    loadCopilotDiagnostics,
    loadCopilotOperatorPlan,
    loadCopilotResearchCard,
    loadCopilotResearchPlan,
    loadCopilotSession,
    loadCopilotSessions,
    promoteCopilotShelfThread,
    renameCopilotSession,
    rejectCopilotMutation,
    restoreCopilotSession,
    selectCopilotArtifact,
    updateCopilotArtifact,
    executeCopilotOperatorPlan,
    streamCopilotResearchCard,
    retryCopilotTurn,
    cancelCopilotRun,
    copilotActiveRun,
    macroDivergences,
    macroEvents,
    macroSeriesHistories,
    macroSnapshot,
    maritimeWorkspace,
    newsFeed,
    portfolioHistory,
    portfolioPerformance,
    portfolioSnapshot,
    providerUsage,
    requestMetrics,
    predictionMarketCalibration,
    predictionMarketComparison,
    predictionMarketDetail,
    predictionMarketHistory,
    predictionMarketOutcomeSeries,
    predictionMarketRelated,
    predictionMarketScreener,
    predictionMarketWallet,
    predictionHistoryRange,
    predictionHistoryResolution,
    predictionHistoryOutcomeId,
    predictionCalibrationLeadTimes,
    predictionCalibrationSample,
    predictionMarketEventBook,
    predictionMarketDepth,
    predictionMarketHandoffs,
    predictionSavedResearch,
    predictionCompareSelection,
    deletePredictionComparisonSet,
    loadPredictionMarketCalibration,
    loadPredictionMarketEventBook,
    loadPredictionSavedResearch,
    savePredictionComparisonSet,
    setPredictionCompareSelection,
    togglePredictionWatchlistEntry,
    refreshSystemStatus,
    researchOverview,
    sitrepIndicesOverview,
    researchDraft,
    researchCompareResult,
    researchResult,
    strategyLabComposition,
    strategyLabCompositionStale,
    strategyLabResearchBook,
    riskResult,
    riskWorkspaceBasis,
    setRiskWorkspaceMode,
    loadPredictionMarketScreener,
    refreshPredictionMarketScreener,
    loadPredictionMarketHistory,
    runPredictionMarketComparison,
    loadCryptoWorkspace,
    previewCopilotContextFingerprint,
    previewCopilotThreadFingerprint,
    runCryptoSyntheticPortfolio,
    runDiagnosticsAction,
    compareResearch,
    restoreStrategyLabResult,
    restoreStrategyLabComposition,
    runResearch,
    saveResearchItem,
    deleteSavedResearchItem,
    clearStrategyLabHandoffs,
    dismissStrategyLabHandoff,
    enqueueAndOpenStrategyLab,
    enqueueStrategyLabHandoff,
    saveFundamentalsDcfModel,
    saveFundamentalsDcfSnapshot,
    saveFundamentalsPeerBasket,
    savedResearchItems,
    selectedFundamentalsTicker,
    sharedEquitySelection,
    selectCryptoToken,
    selectFundamentalsCompany,
    loadFundamentalsDcfSnapshot,
    selectPredictionMarket,
    setResearchDraft,
    setSharedEquitySelection,
    clearSharedEquitySelection,
    clearPortfolioSnapshot,
    setBaseCurrency,
    setMarketDataMode,
    resolvePendingStrategyLabHandoffs,
    strategyLabHandoffQueue,
    strategyLabResult,
    systemStatus,
    toggleConnection,
    riskStressReplay,
    loadRiskStressReplay,
    startNewCopilotSession
  } from "./lib/stores/app";
  import {
    reorderWorkspaceTab,
    resetWorkspaceTabOrder,
    restoreWorkspaceTabOrders,
    workspaceTabOrders,
  } from "./lib/stores/navigation";
  import {
    finishSetup,
    loadSetupReport,
    saveSetupKeys,
    setupError,
    setupReport,
    skipSetup,
  } from "./lib/stores/setup";
  import { isSecIdentityMissingError, type SetupChoices, type SetupStepId } from "./lib/setup-wizard";
  import type {
    CopilotBaseDomain,
    CopilotDomain,
    CopilotDraftMutation,
    CopilotProfile,
    CopilotSourceRef,
    CopilotThreadState,
    CopilotWorkingAnalysis,
    CrossTabHandoffEnvelope,
    CommodityMode,
    CommodityWorkspaceResponse,
    CryptoComparison,
    CryptoDexLiquiditySummary,
    CryptoFlowSummary,
    CryptoPriceHistoryResponse,
    CryptoSyntheticPortfolio,
    CryptoToken,
    CryptoWorkspaceResponse,
    FundamentalsDcfModel,
    FundamentalsDcfSnapshotList,
    FundamentalsFinancials,
    FundamentalsOverview,
    FundamentalsPeers,
    FundamentalsReference,
    FundamentalsReverseValuation,
    FundamentalsSearchResponse,
    IvSessionStatus,
    IvSurface,
    MacroContextState,
    MacroSnapshot,
    MaritimeMode,
    MaritimeWorkspaceResponse,
    PortfolioPerformanceResponse,
    PortfolioSnapshot,
    PredictionHistoryRange,
    PredictionMarket,
    PredictionMarketsMode,
    ResearchResult,
    RiskResult,
    StrategyLabHandoffEnvelope,
    StrategyLabHandoffQueueItem,
    SystemStatus,
    TabId,
    WorkspaceMode
  } from "./lib/api/types";
  import type { CryptoMode } from "./lib/view-models/crypto";
  import type { FundamentalsMode } from "./lib/view-models/fundamentals";
  import type { SitrepFollowUp, SitrepHandoffRequest, SitrepWorkspaceMeta } from "./lib/view-models/sitrep";
  import type { OptionsMode } from "./lib/view-models/iv";
  import type { EquityResearchMode, StrategyLabMode } from "./lib/view-models/research";
  import { maritimeFocusFromHandoff, type MaritimeFocusRequest } from "./lib/view-models/maritime";
  import type { RiskMode } from "./lib/risk-workspace";

  type LazyViewComponent = any;
  type LazyViewModule = { default: LazyViewComponent };
  type LazyViewLoader = () => Promise<LazyViewModule>;

  const viewLoaders: Record<TabId, LazyViewLoader> = {
    portfolio: () => import("./views/PortfolioView.svelte"),
    sitrep: () => import("./views/SitrepView.svelte"),
    ideas: () => import("./views/IdeasView.svelte"),
    equity_research: () => import("./views/EquityResearchView.svelte"),
    strategy_lab: () => import("./views/StrategyLabView.svelte"),
    macro: () => import("./views/MacroView.svelte"),
    commodities: () => import("./views/CommoditiesView.svelte"),
    prediction_markets: () => import("./views/PredictionMarketsView.svelte"),
    crypto: () => import("./views/CryptoView.svelte"),
    fundamentals: () => import("./views/FundamentalsView.svelte"),
    maritime: () => import("./views/MaritimeView.svelte"),
    copilot: () => import("./views/CopilotView.svelte"),
    risk: () => import("./views/RiskView.svelte"),
    iv: () => import("./views/IvView.svelte"),
  };

  type ConsoleEntry = {
    label: string;
    message: string;
    tone: "info" | "warning" | "error" | "action";
  };

  const restoredWorkspaceState = loadPersistedWorkspaceState();

  let systemStatusPoller: AdaptivePoller | null = null;
  let providerUsagePoller: AdaptivePoller | null = null;
  let ivSessionPoller: AdaptivePoller | null = null;
  // Workstream 12, I2: triggered criteria and reviews due for the notification center and Sitrep.
  let ideaNotificationsPoller: AdaptivePoller | null = null;
  let workspaceMode: WorkspaceMode | null = restoredWorkspaceState?.workspaceMode ?? null;
  let navigationSearchResetToken = 0;
  let ivRequestedSymbol = "";
  let ivPollingActive = false;
  let equityResearchMode: EquityResearchMode = persistedMode(restoredWorkspaceState, "equity_research", "overview");
  let strategyLabMode: StrategyLabMode = persistedMode(restoredWorkspaceState, "strategy_lab", "composer");
  let cryptoMode: CryptoMode = persistedMode(restoredWorkspaceState, "crypto", "overview");
  let fundamentalsMode: FundamentalsMode = persistedMode(restoredWorkspaceState, "fundamentals", "overview");
  let fundamentalsWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let riskWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let optionsWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let strategyLabWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let predictionWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let retainedWorkingEvidence: CopilotWorkingAnalysis | null = null;
  let researchWorkingAnalysis: CopilotWorkingAnalysis | null = null;
  let commoditiesMode: CommodityMode = persistedMode(restoredWorkspaceState, "commodities", "overview");
  let maritimeMode: MaritimeMode = persistedMode(restoredWorkspaceState, "maritime", "live_map");
  // Set by an inbound cross-tab handoff so Sealanes opens on the named waterway (GUA-20261021-7).
  let maritimeFocusRequest: MaritimeFocusRequest | null = null;
  let predictionMarketsMode: PredictionMarketsMode = persistedMode(
    restoredWorkspaceState,
    "prediction_markets",
    "screener"
  );
  let optionsMode: OptionsMode = persistedMode(restoredWorkspaceState, "iv", "overview");
  let riskMode: RiskMode = persistedMode(restoredWorkspaceState, "risk", "overview");
  let ideasMode: "board" | "idea" | "review" = persistedMode(restoredWorkspaceState, "ideas", "board");
  let copilotContextTab: TabId = "sitrep";
  let consoleEntries: ConsoleEntry[] = [];
  let diagnosticsOpen = false;
  let sidebarOpen = false;
  let copilotOpen = false;
  let selectedSynthesisDomains: CopilotBaseDomain[] = [];
  let lastDefaultCopilotDomain: CopilotBaseDomain | null | undefined = undefined;
  let latestCopilotHandoff: CrossTabHandoffEnvelope | null = null;
  let preserveOptionsHandoffScope = false;
  let settingsOpen = false;
  // Asistente de primer arranque: se abre solo si el backend informa first_run, o desde Settings.
  let setupOpen = false;
  let setupFirstRun = false;
  let setupAutoOpened = false;
  let setupInitialStep: SetupStepId | null = null;
  // Beta: guía de primeros pasos con nota de privacidad, y «Report a problem».
  let guideOpen = false;
  let guideSection: GuideSection = "guide";
  let reportOpen = false;
  let reportClient: Record<string, string> = {};
  // La identidad SEC falta según el informe del asistente o porque la búsqueda respondió 428.
  $: secIdentityMissing =
    $setupReport?.sec_identity.status === "missing" || isSecIdentityMissingError($fundamentalsSearchState.error);
  let orderedTabs: ReturnType<typeof getOrderedWorkspaceTabs> = [];
  let tabBarTabs: TabBarItem[] = [];
  let synthesisScopeOptions: CopilotGroundingScopeOption[] = [];
  let activeTabCopilotSurface: CopilotSurfaceState;
  let synthesisCopilotSurface: CopilotSurfaceState;
  let copilotSurface: CopilotSurfaceState;
  let activeViewTab: TabId | null = null;
  let activeViewComponent: LazyViewComponent | null = null;
  let activeViewLoading: TabId | null = null;
  let activeViewLoadError: string | null = null;
  let activeViewLoadSequence = 0;
  let riskHandoffRunning = false;
  const loadedViewComponents: Partial<Record<TabId, LazyViewComponent>> = {};

  if (restoredWorkspaceState) {
    activeTab.set(restoredWorkspaceState.activeTab || getWorkspaceHomeTab(restoredWorkspaceState.workspaceMode));
  }

  function normalizeAppTabId(tabId: TabId | "research"): TabId {
    return tabId === "research" ? "equity_research" : tabId;
  }

  $: orderedTabs =
    workspaceMode == null
      ? []
      : getOrderedWorkspaceTabs(workspaceMode, $workspaceTabOrders);
  $: tabBarTabs = orderedTabs.map<TabBarItem>((tab) => ({
    id: tab.id,
    label: tab.label,
    pinned: tab.pinned,
  }));
  $: synthesisScopeOptions = buildSynthesisScopeOptions({
    activeTab: $activeTab,
    workspaceMode,
    system: $systemStatus,
    portfolio: $portfolioSnapshot,
    portfolioPerformance: $portfolioPerformance,
    sitrepMeta: $sitrepWorkspaceMeta,
    overview: $researchOverview,
    research: $researchResult,
    strategy: $strategyLabResult,
    strategyComposition: $strategyLabComposition,
    compareResult: $researchCompareResult,
    strategyLabHandoffs: $strategyLabHandoffQueue,
    macro: $macroContext,
    macroSnapshot: $macroSnapshot,
    commodities: $commoditiesWorkspace,
    maritime: $maritimeWorkspace,
    prediction: $predictionMarketDetail,
    crypto: $cryptoTokenDetail,
    fundamentals: $fundamentalsOverview,
    risk: $riskResult,
    riskWorkspace: $riskWorkspaceBasis,
    ivSurface: $ivSurface,
    ivSession: $ivSession,
    idea: $activeIdea,
  });
  $: {
    const availableDomains = synthesisScopeOptions
      .filter((option) => option.supported && option.domain != null)
      .map((option) => option.domain as CopilotBaseDomain);
    const activeDefaultDomain = resolveDefaultCopilotDomain(
      $activeTab === "copilot" ? copilotContextTab : $activeTab,
      synthesisScopeOptions
    );
    const filteredSelection = selectedSynthesisDomains.filter((domain) =>
      availableDomains.includes(domain)
    );
    const nextSelection =
      activeDefaultDomain !== lastDefaultCopilotDomain
        ? activeDefaultDomain
          ? [activeDefaultDomain]
          : []
        : filteredSelection;
    const changed =
      activeDefaultDomain !== lastDefaultCopilotDomain ||
      nextSelection.length !== selectedSynthesisDomains.length ||
      nextSelection.some((domain, index) => domain !== selectedSynthesisDomains[index]);
    if (changed) {
      selectedSynthesisDomains = nextSelection;
      lastDefaultCopilotDomain = activeDefaultDomain;
    }
  }
  $: activeTabCopilotSurface = buildActiveTabCopilotSurface({
    tab: $activeTab === "copilot" ? copilotContextTab : $activeTab,
    workspaceMode,
    threads: $copilotThreads,
    system: $systemStatus,
    portfolio: $portfolioSnapshot,
    portfolioPerformance: $portfolioPerformance,
    overview: $researchOverview,
    research: $researchResult,
    strategy: $strategyLabResult,
    strategyComposition: $strategyLabComposition,
    compareResult: $researchCompareResult,
    strategyLabHandoffs: $strategyLabHandoffQueue,
    risk: $riskResult,
    riskWorkspace: $riskWorkspaceBasis,
    ivSurface: $ivSurface,
    ivSession: $ivSession,
    macro: $macroContext,
    commodities: $commoditiesWorkspace,
    maritime: $maritimeWorkspace,
    prediction: $predictionMarketDetail,
    crypto: $cryptoTokenDetail,
    fundamentals: $fundamentalsOverview,
    fundamentalsTicker: $selectedFundamentalsTicker,
    idea: $activeIdea,
  });
  $: setRiskWorkspaceMode(riskMode);
  $: persistWorkspaceState(
    workspaceMode == null
      ? null
      : {
          workspaceMode,
          activeTab: isWorkspaceTab(workspaceMode, $activeTab) ? $activeTab : getWorkspaceHomeTab(workspaceMode),
          modes: {
            equity_research: equityResearchMode,
            strategy_lab: strategyLabMode,
            macro: $macroContext.mode,
            crypto: cryptoMode,
            fundamentals: fundamentalsMode,
            commodities: commoditiesMode,
            maritime: maritimeMode,
            prediction_markets: predictionMarketsMode,
            iv: optionsMode,
            risk: riskMode,
            ideas: ideasMode
          }
        }
  );
  $: synthesisCopilotSurface = buildSynthesisCopilotSurface({
    activeTab: $activeTab,
    workspaceMode,
    threads: $copilotThreads,
    scopeOptions: synthesisScopeOptions,
    selectedDomains: selectedSynthesisDomains,
  });
  $: copilotSurface = synthesisCopilotSurface;
  $: if (workspaceMode != null && activeViewTab !== $activeTab) {
    void loadActiveView($activeTab);
  }

  type CopilotGroundingScopeOption = {
    tabId: TabId;
    domain: CopilotBaseDomain | null;
    label: string;
    contextLabel: string;
    fingerprintLabel: string;
    freshnessLabel: string | null;
    warningLabel: string | null;
    supported: boolean;
    disabledReason: string | null;
  };
  type CopilotSurfaceState = {
    supported: boolean;
    domain: CopilotDomain | null;
    triggerLabel: string;
    contextLabel: string;
    domainLabel: string;
    guidance: string;
    placeholder: string;
    thread: CopilotThreadState | null;
    scopeOptions: CopilotGroundingScopeOption[];
    selectedScopeDomains: CopilotBaseDomain[];
    selectionMessage: string | null;
  };

  async function loadActiveView(tabId: TabId) {
    const sequence = ++activeViewLoadSequence;
    const cachedView = loadedViewComponents[tabId] ?? null;
    activeViewTab = tabId;
    activeViewLoadError = null;

    if (cachedView) {
      activeViewComponent = cachedView;
      activeViewLoading = null;
      return;
    }

    activeViewComponent = null;
    activeViewLoading = tabId;

    try {
      const module = await viewLoaders[tabId]();
      loadedViewComponents[tabId] = module.default;
      if (sequence === activeViewLoadSequence) {
        activeViewComponent = module.default;
        activeViewLoading = null;
      }
    } catch (error) {
      if (sequence === activeViewLoadSequence) {
        activeViewLoadError = error instanceof Error ? error.message : String(error);
        activeViewLoading = null;
      }
    }
  }

  async function loadSitrepContext(options: { forceRefresh?: boolean } = {}) {
    // The backend-owned /sitrep/workspace contract composes all six sections
    // server-side; the store fans them out into the per-domain stores.
    await Promise.allSettled([
      loadSitrepWorkspace({ forceRefresh: options.forceRefresh }),
      loadSitrepFollowUps(),
    ]);
  }

  const macroModeLabels: Record<MacroContextState["mode"], string> = {
    snapshot: "Snapshot",
    cross_asset: "Cross-Asset",
    rates_policy: "Rates & Policy",
    events_regimes: "Events / Regimes",
    trade_partners: "Trade Partners",
    country_compare: "Country Compare",
  };

  function describeMacroCopilotContext(context: MacroContextState) {
    return `Macro | ${context.region} | ${context.timeframe} | ${macroModeLabels[context.mode]}`;
  }

  function describeCommoditiesCopilotContext(workspace: CommodityWorkspaceResponse | null) {
    if (!workspace) {
      return "Commodities | Load workspace to ground the Copilot";
    }
    const selected = workspace.market_summaries.find(
      (summary) => summary.instrument.instrument_id === workspace.selected_instrument_id
    );
    const provider = workspace.coverage.provider_label || workspace.coverage.provider_id || "Provider";
    return `Commodities | ${selected?.instrument.name ?? workspace.selected_instrument_id} | ${provider}`;
  }

  function describePortfolioCopilotContext(
    snapshot: PortfolioSnapshot | null,
    performance: PortfolioPerformanceResponse | null,
    system: SystemStatus | null
  ) {
    if (!snapshot) {
      return "Portfolio | Load a portfolio snapshot to ground the Copilot";
    }
    const baseCurrency = snapshot.base_currency || system?.base_currency || "Base";
    const liquidity =
      snapshot.net_liquidation == null
        ? "No net liq"
        : `${snapshot.net_liquidation.toLocaleString("en-US", { maximumFractionDigits: 0 })} ${baseCurrency}`;
    const benchmark = performance?.benchmark_symbol ? ` | ${performance.benchmark_symbol}` : "";
    return `Portfolio | ${liquidity}${benchmark}`;
  }

  function describeResearchCopilotContext(result: ResearchResult | null) {
    if (!result) {
      return "Research | Run analysis to ground the Copilot";
    }
    if (result.scope_type === "single_ticker") {
      return `Research | Single Ticker | ${result.primary_symbol ?? "Unknown"}`;
    }
    return `Research | Synthetic Portfolio | ${result.weights.length} symbols`;
  }

  function describePredictionCopilotContext(detail: PredictionMarket | null) {
    if (!detail) {
      return "Prediction Markets | Select a contract to ground the Copilot";
    }
    return `Prediction Markets | ${detail.venue} | ${detail.title}`;
  }

  function describeCryptoCopilotContext(detail: CryptoToken | null) {
    if (!detail) {
      return "Crypto | Select a token to ground the Copilot";
    }
    const chain = detail.chain ?? detail.asset_platform_id ?? "Unknown chain";
    return `Crypto | ${detail.name} | ${chain}`;
  }

  function describeFundamentalsCopilotContext(
    detail: FundamentalsOverview | null,
    ticker: string | null
  ) {
    if (!detail) {
      return `Fundamentals | ${ticker ?? "Load a company"} to ground the Copilot`;
    }
    const latestPeriod = detail.company.latest_report_period
      ? new Date(detail.company.latest_report_period).getFullYear()
      : "latest";
    return `Fundamentals | ${detail.company.ticker} | FY ${latestPeriod}`;
  }

  function describeRiskCopilotContext(result: RiskResult | null, mode: "portfolio" | "research" | "research_book" | null) {
    if (!result) {
      return "Risk | Run a risk pass to ground the Copilot";
    }
    const coverage = result.metrics.risk_coverage_ratio;
    const coverageLabel =
      coverage == null ? "coverage unknown" : `${(coverage * 100).toFixed(1)}% coverage`;
    const sourceLabel =
      result.source_label ?? (mode === "research_book" ? "Strategy Lab book" : mode === "research" ? "Research" : "Portfolio");
    return `Risk | ${sourceLabel} | ${coverageLabel}`;
  }

  function resolveIvCopilotSurface(
    surface: IvSurface | null,
    session: IvSessionStatus | null
  ) {
    if (surface && (surface.snapshot_available || surface.points > 0 || surface.expiries.length > 0)) {
      return surface;
    }
    const sessionSurface = session?.surface ?? null;
    if (sessionSurface && (sessionSurface.snapshot_available || sessionSurface.points > 0 || sessionSurface.expiries.length > 0)) {
      return sessionSurface;
    }
    return surface ?? sessionSurface;
  }

  function describeIvCopilotContext(
    surface: IvSurface | null,
    session: IvSessionStatus | null
  ) {
    const activeSurface = resolveIvCopilotSurface(surface, session);
    if (!activeSurface || (!activeSurface.snapshot_available && activeSurface.points === 0)) {
      return "Options | Load a surface snapshot to ground the Copilot";
    }
    return `Options | ${activeSurface.symbol} | ${activeSurface.expiries.length} expiries x ${activeSurface.strikes.length} strikes`;
  }

  function formatShortTimestamp(timestamp: string | null | undefined) {
    if (!timestamp) {
      return null;
    }
    const normalized = timestamp.replace("T", " ").replace("Z", "");
    return normalized.slice(0, 16);
  }

  function formatWarningLabel(count: number) {
    if (count <= 0) {
      return null;
    }
    return count === 1 ? "1 warning" : `${count} warnings`;
  }

  function shortFingerprint(value: string) {
    let hash = 2166136261;
    for (let index = 0; index < value.length; index += 1) {
      hash ^= value.charCodeAt(index);
      hash = Math.imul(hash, 16777619);
    }
    return `FP ${(hash >>> 0).toString(16).padStart(8, "0")}`;
  }

  const COPILOT_CONTEXT_DEFINITIONS: Array<{
    tabId: TabId;
    domain: CopilotBaseDomain | null;
    label: string;
    unavailableLabel: string;
  }> = [
    { tabId: "portfolio", domain: "portfolio", label: "Portfolio", unavailableLabel: "Load a portfolio snapshot" },
    { tabId: "sitrep", domain: "sitrep", label: "SITREP", unavailableLabel: "Load the SITREP workspace" },
    { tabId: "equity_research", domain: "equity_research", label: "Equity Research", unavailableLabel: "Load Equity Research overview or run Scope Analysis" },
    { tabId: "strategy_lab", domain: "strategy_lab", label: "Strategy Lab", unavailableLabel: "Run a Strategy Lab import, composition, or comparison" },
    { tabId: "macro", domain: "macro", label: "Macro", unavailableLabel: "Load the Macro workspace" },
    { tabId: "prediction_markets", domain: "prediction_markets", label: "Prediction Markets", unavailableLabel: "Select and load a prediction market" },
    { tabId: "crypto", domain: "crypto", label: "Crypto", unavailableLabel: "Select and load a crypto token" },
    { tabId: "fundamentals", domain: "fundamentals", label: "Fundamentals", unavailableLabel: "Select and load a Fundamentals company" },
    { tabId: "commodities", domain: "commodities", label: "Commodities", unavailableLabel: "Load the Commodities workspace" },
    { tabId: "maritime", domain: "maritime", label: "Sealanes", unavailableLabel: "Load the Sealanes workspace" },
    { tabId: "risk", domain: "risk", label: "Risk", unavailableLabel: "Run a Risk computation" },
    { tabId: "iv", domain: "iv", label: "Options", unavailableLabel: "Load an options surface" },
    // I5: la idea abierta en Ideas (tesis, evidencias, criterios, seguimiento hipotético).
    { tabId: "ideas", domain: "ideas", label: "Ideas", unavailableLabel: "Open an idea in the Ideas tab" },
  ];

  function contextDefinitionForDomain(domain: CopilotBaseDomain) {
    return COPILOT_CONTEXT_DEFINITIONS.find((definition) => definition.domain === domain);
  }

  function resolveDefaultCopilotDomain(
    tabId: TabId,
    options: CopilotGroundingScopeOption[]
  ): CopilotBaseDomain | null {
    const match = options.find((option) => option.tabId === tabId && option.supported && option.domain != null);
    return match?.domain ?? null;
  }

  function describeSitrepCopilotContext(meta: SitrepWorkspaceMeta) {
    const degraded = meta.section_warnings.length;
    const sectionLabel = `${meta.sections.length} section${meta.sections.length === 1 ? "" : "s"}`;
    return degraded
      ? `SITREP | ${sectionLabel} | ${degraded} degraded`
      : `SITREP | ${sectionLabel} loaded`;
  }

  function describeIdeaCopilotContext(idea: Idea): string {
    const criteria = idea.criteria.length;
    return `${idea.title} · ${idea.status} · ${criteria} ${criteria === 1 ? "criterion" : "criteria"}`;
  }

  function buildSynthesisScopeOptions({
    activeTab,
    workspaceMode,
    system,
    portfolio,
    portfolioPerformance,
    sitrepMeta,
    overview,
    research,
    strategy,
    strategyComposition,
    compareResult,
    strategyLabHandoffs,
    macro,
    macroSnapshot,
    commodities,
    maritime,
    prediction,
    crypto,
    fundamentals,
    risk,
    riskWorkspace,
    ivSurface,
    ivSession,
    idea,
  }: {
    activeTab: TabId;
    workspaceMode: WorkspaceMode | null;
    system: SystemStatus | null;
    portfolio: PortfolioSnapshot | null;
    portfolioPerformance: PortfolioPerformanceResponse | null;
    sitrepMeta: SitrepWorkspaceMeta | null;
    overview: typeof $researchOverview;
    research: ResearchResult | null;
    strategy: typeof $strategyLabResult;
    strategyComposition: typeof $strategyLabComposition;
    compareResult: typeof $researchCompareResult;
    strategyLabHandoffs: StrategyLabHandoffQueueItem[];
    macro: MacroContextState;
    macroSnapshot: MacroSnapshot | null;
    commodities: CommodityWorkspaceResponse | null;
    maritime: MaritimeWorkspaceResponse | null;
    prediction: PredictionMarket | null;
    crypto: CryptoToken | null;
    fundamentals: FundamentalsOverview | null;
    risk: RiskResult | null;
    riskWorkspace: "portfolio" | "research" | "research_book" | null;
    ivSurface: IvSurface | null;
    ivSession: IvSessionStatus | null;
    idea: Idea | null;
  }): CopilotGroundingScopeOption[] {
    const options: CopilotGroundingScopeOption[] = [];
    const pushedDomains = new Set<CopilotBaseDomain>();
    const pushOption = (
      domain: CopilotBaseDomain,
      contextLabel: string,
      freshnessLabel: string | null,
      warningLabel: string | null
    ) => {
      const fingerprint = previewCopilotContextFingerprint(domain, { workspaceMode });
      const definition = contextDefinitionForDomain(domain);
      pushedDomains.add(domain);
      options.push({
        tabId: definition?.tabId ?? activeTab,
        domain,
        label: definition?.label ?? domain.charAt(0).toUpperCase() + domain.slice(1),
        contextLabel,
        fingerprintLabel: shortFingerprint(fingerprint),
        freshnessLabel,
        warningLabel,
        supported: true,
        disabledReason: null
      });
    };

    if (portfolio) {
      pushOption(
        "portfolio",
        describePortfolioCopilotContext(portfolio, portfolioPerformance, system),
        formatShortTimestamp(portfolio.timestamp)
          ? `Snapshot ${formatShortTimestamp(portfolio.timestamp)}`
          : null,
        formatWarningLabel(
          portfolio.warnings.length + (portfolioPerformance?.warnings.length ?? 0)
        )
      );
    }

    if (sitrepMeta) {
      pushOption(
        "sitrep",
        describeSitrepCopilotContext(sitrepMeta),
        formatShortTimestamp(sitrepMeta.retrieved_at)
          ? `Workspace ${formatShortTimestamp(sitrepMeta.retrieved_at)}`
          : null,
        formatWarningLabel(sitrepMeta.section_warnings.length)
      );
    }

    if (research) {
      const researchTimestamp =
        research.snapshot?.timestamp ??
        research.performance_points[research.performance_points.length - 1]?.timestamp ??
        null;
      pushOption(
        "research",
        describeResearchCopilotContext(research),
        formatShortTimestamp(researchTimestamp)
          ? `Result ${formatShortTimestamp(researchTimestamp)}`
          : null,
        formatWarningLabel(research.warnings.length)
      );
    }

    if (overview || research) {
      const overviewTimestamp = overview?.retrieved_at ?? null;
      const researchTimestamp =
        research?.snapshot?.timestamp ??
        research?.performance_points[research.performance_points.length - 1]?.timestamp ??
        null;
      pushOption(
        "equity_research",
        research ? describeResearchCopilotContext(research) : (overview?.universe_label ?? "Equity overview"),
        formatShortTimestamp(researchTimestamp ?? overviewTimestamp)
          ? `Context ${formatShortTimestamp(researchTimestamp ?? overviewTimestamp)}`
          : null,
        formatWarningLabel((research?.warnings.length ?? 0) + (overview?.warnings.length ?? 0))
      );
    }

    const currentStrategyLabHandoffs = strategyLabHandoffs.filter((item) => !item.stale);
    if (strategy || strategyComposition || compareResult || currentStrategyLabHandoffs.length) {
      const strategyWarnings =
        (strategyComposition?.warnings.length ?? 0) +
        (strategy?.warnings.length ?? 0) +
        (compareResult?.warnings.length ?? 0) +
        currentStrategyLabHandoffs.reduce(
          (count, item) => count + item.handoff.warnings.length + (item.resolved?.warnings.length ?? 0) + (item.error ? 1 : 0),
          0
        );
      pushOption(
        "strategy_lab",
        strategyComposition?.name ??
          strategy?.name ??
          (compareResult
            ? `${compareResult.left.label} vs ${compareResult.right.label}`
            : currentStrategyLabHandoffs.length
              ? `${currentStrategyLabHandoffs.length} Strategy Lab handoff${currentStrategyLabHandoffs.length === 1 ? "" : "s"}`
              : "Strategy Lab"),
        formatShortTimestamp(strategyComposition?.retrieved_at ?? strategy?.retrieved_at ?? null)
          ? `Result ${formatShortTimestamp(strategyComposition?.retrieved_at ?? strategy?.retrieved_at ?? null)}`
          : currentStrategyLabHandoffs.length
            ? `${currentStrategyLabHandoffs.filter((item) => item.status === "resolved").length} resolved / ${currentStrategyLabHandoffs.filter((item) => item.status === "pending" || item.status === "resolving").length} pending`
          : null,
        formatWarningLabel(strategyWarnings)
      );
    }

    if (macroSnapshot) {
      pushOption(
        "macro",
        describeMacroCopilotContext(macro),
        formatShortTimestamp(macroSnapshot.retrieved_at)
          ? `Snapshot ${formatShortTimestamp(macroSnapshot.retrieved_at)}`
          : null,
        formatWarningLabel(macroSnapshot.warnings.length)
      );
    }

    if (commodities) {
      pushOption(
        "commodities",
        describeCommoditiesCopilotContext(commodities),
        formatShortTimestamp(commodities.coverage.source_timestamp ?? commodities.retrieved_at)
          ? `Data ${formatShortTimestamp(commodities.coverage.source_timestamp ?? commodities.retrieved_at)}`
          : commodities.coverage.freshness_label
            ? `Freshness ${commodities.coverage.freshness_label}`
            : null,
        formatWarningLabel(commodities.warnings.length + commodities.coverage.caveats.length)
      );
    }

    if (maritime) {
      pushOption(
        "maritime",
        `Sealanes | ${maritime.mode.replaceAll("_", " ")} | ${maritime.coverage.coverage_status}`,
        formatShortTimestamp(maritime.coverage.source_timestamp ?? maritime.retrieved_at)
          ? `Data ${formatShortTimestamp(maritime.coverage.source_timestamp ?? maritime.retrieved_at)}`
          : `Freshness ${maritime.coverage.freshness_label}`,
        formatWarningLabel(maritime.warnings.length + maritime.coverage.caveats.length)
      );
    }

    if (prediction) {
      pushOption(
        "prediction_markets",
        describePredictionCopilotContext(prediction),
        prediction.freshness?.status
          ? `Freshness ${prediction.freshness.status}`
          : formatShortTimestamp(prediction.retrieved_at)
            ? `Market ${formatShortTimestamp(prediction.retrieved_at)}`
            : null,
        prediction.freshness?.is_stale || prediction.freshness?.is_broken
          ? "Freshness warning"
          : null
      );
    }

    if (idea) {
      pushOption("ideas", describeIdeaCopilotContext(idea), null, null);
    }

    if (crypto) {
      pushOption(
        "crypto",
        describeCryptoCopilotContext(crypto),
        formatShortTimestamp(crypto.retrieved_at)
          ? `Token ${formatShortTimestamp(crypto.retrieved_at)}`
          : null,
        null
      );
    }

    if (fundamentals) {
      pushOption(
        "fundamentals",
        describeFundamentalsCopilotContext(fundamentals, fundamentals.company.ticker),
        formatShortTimestamp(fundamentals.company.retrieved_at)
          ? `Company ${formatShortTimestamp(fundamentals.company.retrieved_at)}`
          : null,
        formatWarningLabel(fundamentals.warnings.length)
      );
    }

    if (risk) {
      pushOption(
        "risk",
        describeRiskCopilotContext(risk, riskWorkspace ?? workspaceMode),
        null,
        formatWarningLabel(risk.warnings.length)
      );
    }

    const activeIvSurface = resolveIvCopilotSurface(ivSurface, ivSession);
    if (
      activeIvSurface &&
      (activeIvSurface.snapshot_available ||
        activeIvSurface.points > 0 ||
        activeIvSurface.expiries.length > 0)
    ) {
      pushOption(
        "iv",
        describeIvCopilotContext(ivSurface, ivSession),
        formatShortTimestamp(activeIvSurface.timestamp)
          ? `${activeIvSurface.delayed ? "Delayed" : "Surface"} ${formatShortTimestamp(activeIvSurface.timestamp)}`
          : activeIvSurface.delayed
            ? "Delayed surface"
            : null,
        formatWarningLabel(activeIvSurface.warnings.length + (ivSession?.messages.length ?? 0))
      );
    }

    for (const definition of COPILOT_CONTEXT_DEFINITIONS) {
      if (definition.domain != null && pushedDomains.has(definition.domain)) {
        continue;
      }
      options.push({
        tabId: definition.tabId,
        domain: definition.domain,
        label: definition.label,
        contextLabel: definition.unavailableLabel,
        fingerprintLabel: "Unavailable",
        freshnessLabel: null,
        warningLabel: definition.domain == null ? "Not wired" : "Context required",
        supported: false,
        disabledReason: definition.unavailableLabel
      });
    }

    return [...options].sort((left, right) => {
      if (left.tabId === activeTab) {
        return -1;
      }
      if (right.tabId === activeTab) {
        return 1;
      }
      const leftIndex = COPILOT_CONTEXT_DEFINITIONS.findIndex((definition) => definition.tabId === left.tabId);
      const rightIndex = COPILOT_CONTEXT_DEFINITIONS.findIndex((definition) => definition.tabId === right.tabId);
      return leftIndex - rightIndex;
    });
  }

  function buildActiveTabCopilotSurface({
    tab,
    workspaceMode,
    threads,
    system,
    portfolio,
    portfolioPerformance,
    overview,
    research,
    strategy,
    strategyComposition,
    compareResult,
    strategyLabHandoffs,
    risk,
    riskWorkspace,
    ivSurface,
    ivSession,
    macro,
    commodities,
    maritime,
    prediction,
    crypto,
    fundamentals,
    fundamentalsTicker,
    idea,
  }: {
    tab: TabId;
    workspaceMode: WorkspaceMode | null;
    threads: Record<CopilotDomain, CopilotThreadState>;
    system: SystemStatus | null;
    portfolio: PortfolioSnapshot | null;
    portfolioPerformance: PortfolioPerformanceResponse | null;
    overview: typeof $researchOverview;
    research: ResearchResult | null;
    strategy: typeof $strategyLabResult;
    strategyComposition: typeof $strategyLabComposition;
    compareResult: typeof $researchCompareResult;
    strategyLabHandoffs: StrategyLabHandoffQueueItem[];
    risk: RiskResult | null;
    riskWorkspace: "portfolio" | "research" | "research_book" | null;
    ivSurface: IvSurface | null;
    ivSession: IvSessionStatus | null;
    macro: MacroContextState;
    commodities: CommodityWorkspaceResponse | null;
    maritime: MaritimeWorkspaceResponse | null;
    prediction: PredictionMarket | null;
    crypto: CryptoToken | null;
    fundamentals: FundamentalsOverview | null;
    fundamentalsTicker: string | null;
    idea: Idea | null;
  }): CopilotSurfaceState {
    if (tab === "portfolio") {
      return {
        supported: portfolio != null,
        domain: "portfolio",
        triggerLabel: portfolio ? "Portfolio context" : "Load portfolio",
        contextLabel: describePortfolioCopilotContext(portfolio, portfolioPerformance, system),
        domainLabel: "Portfolio",
        guidance:
          portfolio != null
            ? "Grounded in the active portfolio snapshot, local history, and performance overlay. Gamma stays read-only and the Copilot should stay attached to the live book context."
            : "Load a portfolio snapshot before generating a research card from the portfolio workspace.",
        placeholder:
          "Frame concentration risk, benchmark slippage, capital deployment, or the next diagnostic angle.",
        thread: threads.portfolio,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "equity_research") {
      return {
        supported: overview != null || research != null,
        domain: "equity_research",
        triggerLabel: research ? "Equity scope" : overview ? "Equity overview" : "Load overview",
        contextLabel: research ? describeResearchCopilotContext(research) : (overview?.universe_label ?? "No equity context"),
        domainLabel: "Equity Research",
        guidance:
          overview != null || research != null
            ? "Grounded in the active research run, including weights, coverage, benchmark overlap, and forwarded snapshot context."
            : "Load Equity Research overview or run Scope Analysis before generating a research card.",
        placeholder:
          "Stress-test the active scope, sharpen the hypothesis, or identify the cleanest next comparison.",
        thread: threads.equity_research,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "strategy_lab") {
      const currentHandoffs = strategyLabHandoffs.filter((item) => !item.stale);
      const hasStrategyContext =
        strategy != null || strategyComposition != null || compareResult != null || currentHandoffs.length > 0;
      const resolvedHandoffs = currentHandoffs.filter((item) => item.status === "resolved").length;
      const pendingHandoffs = currentHandoffs.filter((item) => item.status === "pending" || item.status === "resolving").length;
      const strategyContextLabel =
        strategyComposition?.name ??
        strategy?.name ??
        (compareResult
          ? `${compareResult.left.label} vs ${compareResult.right.label}`
          : currentHandoffs.length
            ? `${currentHandoffs.length} handoff${currentHandoffs.length === 1 ? "" : "s"} (${resolvedHandoffs} resolved / ${pendingHandoffs} pending)`
            : "No strategy context");
      return {
        supported: hasStrategyContext,
        domain: "strategy_lab",
        triggerLabel: strategyComposition
          ? "Composition"
          : strategy
            ? "Strategy run"
            : compareResult
              ? "Comparison"
              : currentHandoffs.length
                ? "Handoff context"
                : "Run strategy",
        contextLabel: strategyContextLabel,
        domainLabel: "Strategy Lab",
        guidance:
          hasStrategyContext
            ? "Grounded in imported returns, composed research objects, and comparison outputs. Gamma remains read-only and does not execute trades."
            : "Run a Strategy Lab import, composition, comparison, or queue a current handoff before generating a research card.",
        placeholder:
          "Pressure-test the active strategy, identify robustness gaps, or frame the next portfolio experiment.",
        thread: threads.strategy_lab,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "macro") {
      return {
        supported: true,
        domain: "macro",
        triggerLabel: "Macro context",
        contextLabel: describeMacroCopilotContext(macro),
        domainLabel: "Macro",
        guidance:
          "Grounded in the current Macro workspace. Gamma stays read-only and the Copilot should separate evidence-backed claims from inference.",
        placeholder:
          "Map the active regime, stress-test the leading divergence, or frame the catalyst path.",
        thread: threads.macro,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "commodities") {
      return {
        supported: commodities != null,
        domain: "commodities",
        triggerLabel: commodities ? "Commodities context" : "Load workspace",
        contextLabel: describeCommoditiesCopilotContext(commodities),
        domainLabel: "Commodities",
        guidance:
          commodities != null
            ? "Grounded in the loaded Commodities workspace: market summaries, curves, spreads, inventories, events, warnings, and provider caveats. Gamma remains read-only."
            : "Load the Commodities workspace before generating a research card.",
        placeholder:
          "Pressure-test the selected commodity setup, compare curve and inventory context, or frame the cleanest cross-domain handoff.",
        thread: threads.commodities,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "maritime") {
      return {
        supported: maritime != null,
        domain: "maritime",
        triggerLabel: maritime ? "Sealanes context" : "Load workspace",
        contextLabel: maritime
          ? `Sealanes | ${maritime.mode.replaceAll("_", " ")} | ${maritime.coverage.coverage_status}`
          : "No Sealanes context",
        domainLabel: "Sealanes",
        guidance:
          maritime != null
            ? "Grounded in normalized MaritimeService route and chokepoint context with explicit AIS, historical-coverage, inference, and provider caveats. Gamma does not invent congestion or maritime risk labels."
            : "Load the Sealanes workspace before generating a research card.",
        placeholder:
          "Inspect a chokepoint observation, trace a supported route context, or enumerate the missing AIS and historical coverage.",
        thread: threads.maritime,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "prediction_markets") {
      return {
        supported: prediction != null,
        domain: "prediction_markets",
        triggerLabel: prediction ? "Market context" : "Select a market",
        contextLabel: describePredictionCopilotContext(prediction),
        domainLabel: "Prediction Markets",
        guidance:
          "Grounded in the selected market, its history, related contracts, flow, and calibration panels. Gamma remains a read-only research environment.",
        placeholder:
          "Test the repricing thesis, compare probability against flow, or frame the cleanest consistency check.",
        thread: threads.prediction_markets,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "ideas") {
      return {
        supported: idea != null,
        domain: "ideas",
        triggerLabel: idea ? "Idea context" : "Open an idea",
        contextLabel: idea ? describeIdeaCopilotContext(idea) : "Open an idea in the Ideas tab first.",
        domainLabel: "Ideas",
        guidance:
          "Grounded in the open idea: thesis, frozen evidence, criteria and their states, test and risk snapshots and the hypothetical tracking record. Copilot can explain and draft a new idea for you to accept; it never activates, closes or edits one.",
        placeholder: "Review this idea against what happened, explain a criterion, or draft a follow-up idea for you to accept.",
        thread: threads.ideas,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "crypto") {
      return {
        supported: crypto != null,
        domain: "crypto",
        triggerLabel: crypto ? "Crypto context" : "Select a token",
        contextLabel: describeCryptoCopilotContext(crypto),
        domainLabel: "Crypto",
        guidance:
          "Grounded in the selected token, its price history, liquidity summary, and default relative comparison. Gamma remains a read-only research environment.",
        placeholder:
          "Pressure-test the token thesis, challenge the narrative fit, or compare liquidity quality versus the current benchmark.",
        thread: threads.crypto,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "fundamentals") {
      return {
        supported: fundamentals != null,
        domain: "fundamentals",
        triggerLabel: fundamentals ? "Fundamentals context" : "Select company",
        contextLabel: describeFundamentalsCopilotContext(fundamentals, fundamentalsTicker),
        domainLabel: "Fundamentals",
        guidance:
          fundamentals != null
            ? "Grounded in the selected company, filings, normalized statements, peer basket, DCF state, and reverse valuation. Gamma remains read-only."
            : "Select and load a Fundamentals company before generating a research card.",
        placeholder:
          "Pressure-test implied expectations, compare peers, or frame the cleanest filing-backed valuation question.",
        thread: threads.fundamentals,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "risk") {
      return {
        supported: risk != null,
        domain: "risk",
        triggerLabel: risk ? "Risk context" : "Run risk",
        contextLabel: describeRiskCopilotContext(risk, riskWorkspace ?? workspaceMode),
        domainLabel: "Risk",
        guidance:
          risk != null
            ? "Grounded in the active risk result, including coverage, benchmark overlap, contribution-to-risk, exclusions, and Monte Carlo output."
            : "Run a core or Monte Carlo risk pass before generating a research card from the risk workspace.",
        placeholder:
          "Explain the main VaR driver, isolate the cleanest hedge question, or challenge the current coverage assumptions.",
        thread: threads.risk,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    if (tab === "iv") {
      const activeIvSurface = resolveIvCopilotSurface(ivSurface, ivSession);
      const ivAvailable =
        activeIvSurface != null &&
        (activeIvSurface.snapshot_available || activeIvSurface.points > 0 || activeIvSurface.expiries.length > 0);
      return {
        supported: ivAvailable,
        domain: "iv",
        triggerLabel: ivAvailable ? "Options context" : "Load surface",
        contextLabel: describeIvCopilotContext(ivSurface, ivSession),
        domainLabel: "Options",
        guidance:
          ivAvailable
            ? "Grounded in the active options surface and session state. Gamma remains read-only, so the Copilot should focus on surface interpretation, term structure, and caveats."
            : "Load an options surface snapshot before generating a research card from the Options workspace.",
        placeholder:
          "Interpret the term structure, flag skew caveats, or frame the cleanest surface-comparison question.",
        thread: threads.iv,
        scopeOptions: [],
        selectedScopeDomains: [],
        selectionMessage: null,
      };
    }

    return {
      supported: false,
      domain: null,
      triggerLabel: "Unavailable",
      contextLabel: "Copilot context is unavailable for the active tab.",
      domainLabel: "Copilot",
      guidance: "The Copilot needs an active Gamma tab context before it can generate a research card.",
      placeholder: "Load the required Gamma context to use Copilot.",
      thread: null,
      scopeOptions: [],
      selectedScopeDomains: [],
      selectionMessage: null,
    };
  }

  function buildSynthesisCopilotSurface({
    activeTab,
    workspaceMode,
    threads,
    scopeOptions,
    selectedDomains,
  }: {
    activeTab: TabId;
    workspaceMode: WorkspaceMode | null;
    threads: Record<CopilotDomain, CopilotThreadState>;
    scopeOptions: CopilotGroundingScopeOption[];
    selectedDomains: CopilotBaseDomain[];
  }): CopilotSurfaceState {
    const selectedScopeOptions = scopeOptions.filter((option) =>
      option.domain != null && option.supported && selectedDomains.includes(option.domain)
    );
    const resolvedDomain: CopilotDomain =
      selectedScopeOptions.length === 1
        ? (selectedScopeOptions[0].domain as CopilotBaseDomain)
        : "synthesis";
    const selectionFingerprint = previewCopilotThreadFingerprint(resolvedDomain, {
      workspaceMode,
      synthesisDomains:
        resolvedDomain === "synthesis"
          ? selectedScopeOptions.map((option) => option.domain as CopilotBaseDomain)
          : undefined,
      activeTabId: activeTab,
    });
    const storedThread = threads[resolvedDomain];
    const scopeChanged =
      storedThread.entries.length > 0 &&
      storedThread.contextFingerprint != null &&
      storedThread.contextFingerprint !== selectionFingerprint;
    const visibleThread =
      storedThread.contextFingerprint == null ||
      storedThread.contextFingerprint === selectionFingerprint
        ? storedThread
        : null;
    const selectedLabels = selectedScopeOptions.map((option) => option.label);
    const supported = selectedScopeOptions.length >= 1;
    const scopeSummary =
      selectedLabels.length > 0
        ? selectedLabels.length <= 3
          ? selectedLabels.join(" + ")
          : `${selectedLabels.slice(0, 3).join(" + ")} + ${selectedLabels.length - 3} more`
        : "Select a Gamma context";
    const selectionMessage =
      scopeChanged
        ? "The context scope changed. Generating starts a new Copilot thread."
        : supported
          ? `${selectedScopeOptions.length} Gamma context${selectedScopeOptions.length === 1 ? "" : "s"} selected.`
          : "Select at least one available Gamma context.";

    return {
      supported,
      domain: resolvedDomain,
      triggerLabel: supported ? "Context-grounded Copilot" : "Select context",
      contextLabel: `Context | ${scopeSummary}`,
      domainLabel: selectedScopeOptions.length === 1 ? selectedScopeOptions[0].label : "Copilot Context",
      guidance: supported
        ? "Grounded only in the selected Gamma context tabs. Gamma remains read-only, and Copilot should preserve provenance, warnings, and domain-specific caveats."
        : "Load a Gamma tab, then pick it from the Context selector above.",
      placeholder:
        "Ask for a grounded thesis, contradiction, operator run, or next research test across the selected context tabs.",
      thread: visibleThread,
      scopeOptions,
      selectedScopeDomains: selectedDomains,
      selectionMessage,
    };
  }

  onMount(() => {
    restoreWorkspaceTabOrders();
    markStartupBegin();
    void bootstrapApp().finally(() => markStartupUsable(workspaceMode == null ? "landing" : $activeTab));
    systemStatusPoller = createAdaptivePoller({
      task: async () => Boolean(await refreshSystemStatus()),
      baseDelayMs: 15_000,
      maxDelayMs: 120_000,
      runImmediately: false
    });
    providerUsagePoller = createAdaptivePoller({
      task: async () => Boolean(await loadProviderUsage()),
      baseDelayMs: 30_000,
      maxDelayMs: 180_000,
      runImmediately: false
    });
    ivSessionPoller = createAdaptivePoller({
      task: async () => {
        const session = await loadIvSession();
        return { ok: Boolean(session), nextDelayMs: session?.running ? 1_500 : 10_000 };
      },
      baseDelayMs: 1_500,
      maxDelayMs: 30_000,
      runImmediately: false
    });
    systemStatusPoller.start();
    ideaNotificationsPoller = createAdaptivePoller({
      task: async () => Boolean(await loadIdeaNotifications()),
      baseDelayMs: 60_000,
      maxDelayMs: 300_000,
      runImmediately: true
    });
    ideaNotificationsPoller.start();
    const handleGlobalKeydown = (event: KeyboardEvent) => {
      void handleAppKeydown(event);
    };
    const uninstallExternalLinkHandler = installExternalLinkHandler(document, {
      logger: console,
    });
    window.addEventListener("keydown", handleGlobalKeydown);
    return () => {
      uninstallExternalLinkHandler();
      window.removeEventListener("keydown", handleGlobalKeydown);
      systemStatusPoller?.stop();
      providerUsagePoller?.stop();
      ivSessionPoller?.stop();
      ideaNotificationsPoller?.stop();
      stopIvPolling();
    };
  });

  function appendEntries(
    target: ConsoleEntry[],
    label: string,
    lines: string[] | undefined | null,
    tone: ConsoleEntry["tone"]
  ) {
    for (const line of lines ?? []) {
      if (line?.trim()) {
        target.push({ label, message: line, tone });
      }
    }
  }

  async function bootstrapApp() {
    void openSetupIfFirstRun();
    const status = await refreshSystemStatus();
    if (!restoredWorkspaceState) return;
    await hydrateTab(restoredWorkspaceState.activeTab, status);
  }

  async function openSetupIfFirstRun() {
    const report = await loadSetupReport();
    if (report?.first_run && !setupAutoOpened) {
      setupAutoOpened = true;
      setupFirstRun = true;
      setupInitialStep = null;
      setupOpen = true;
    }
  }

  function handleOpenSetup() {
    void openSetup(null);
  }

  function handleOpenSecIdentitySetup() {
    void openSetup("identity");
  }

  async function openSetup(step: SetupStepId | null) {
    setupInitialStep = step;
    settingsOpen = false;
    sidebarOpen = false;
    copilotOpen = false;
    setupFirstRun = Boolean($setupReport?.first_run);
    // El asistente crea su borrador con el primer informe que recibe: se fuerza uno fresco.
    setupReport.set(null);
    setupError.set("");
    setupOpen = true;
    await loadSetupReport();
  }

  function handleCloseSetup() {
    setupOpen = false;
  }

  async function handleOpenGuide(section: GuideSection = "guide") {
    settingsOpen = false;
    reportOpen = false;
    guideSection = section;
    guideOpen = true;
    // La ruta del .env sale del informe de Setup; se lee si aún no está.
    if (!$setupReport) await loadSetupReport();
  }

  function handleOpenReportProblem() {
    // Solo lo que el backend acepta en client; él lo vuelve a filtrar y sanear.
    reportClient = {
      user_agent: typeof navigator === "undefined" ? "" : navigator.userAgent,
      active_tab: workspaceMode == null ? "landing" : $activeTab,
      last_error: $lastError.trim()
    };
    settingsOpen = false;
    guideOpen = false;
    reportOpen = true;
  }

  async function handleSetupFinish(choices: SetupChoices) {
    const identityWasMissing = $setupReport?.sec_identity.status === "missing";
    const result = await finishSetup(choices);
    if (result.ok) {
      await loadDiagnostics();
      // Con la identidad SEC recién guardada, Fundamentals puede volver a consultar sin recargar.
      if (
        identityWasMissing &&
        $setupReport?.sec_identity.status === "configured" &&
        workspaceMode != null &&
        $activeTab === "fundamentals"
      ) {
        await hydrateTab("fundamentals");
      }
      if (
        result.currencyChanged &&
        workspaceMode === "portfolio" &&
        ($systemStatus?.mock_mode || $systemStatus?.connection.connected)
      ) {
        await loadPortfolioSnapshot();
      }
    }
    return result;
  }

  async function handleSetupTestConnection() {
    if (!$systemStatus?.connection.connected) {
      await handleConnectionToggle();
    }
    await loadSetupReport();
  }

  async function hydrateTab(tab: TabId, status: SystemStatus | null = $systemStatus) {
    await hydrateActiveWorkspace(tab, status, {
      portfolio: loadPortfolioSnapshot,
      sitrep: loadSitrepContext,
      ideas: loadIdeasWorkspace,
      equityResearch: async () => {
        await Promise.allSettled([loadResearchOverview(), loadSavedResearch()]);
      },
      strategyLab: loadSavedResearch,
      macro: loadMacroWorkspace,
      commodities: () => loadCommoditiesWorkspace({ mode: commoditiesMode }),
      predictionMarkets: loadPredictionMarketScreener,
      crypto: loadCryptoWorkspace,
      fundamentals: () => loadFundamentalsSearch({ query: $selectedFundamentalsTicker ?? undefined }),
      maritime: () => loadMaritimeWorkspace({ mode: maritimeMode }),
      copilot: handleLoadCopilotWorkspaceState,
      risk: async () => {
        if (workspaceMode === "portfolio" && (status?.mock_mode || status?.connection.connected)) {
          await loadPortfolioSnapshot();
        } else {
          await applySharedEquityToTab("risk");
        }
      },
      iv: async () => {
        const autoLoaded = await loadResearchIvContext();
        if (!autoLoaded) await loadIvSession();
      }
    });
  }

  $: if (ivSessionPoller) {
    const shouldPollIv = workspaceMode != null && $activeTab === "iv";
    if (shouldPollIv && !ivPollingActive) {
      ivPollingActive = true;
      void loadIvSession();
      startIvPolling();
    } else if (!shouldPollIv && ivPollingActive) {
      ivPollingActive = false;
      stopIvPolling();
    }
  }

  $: if (providerUsagePoller) {
    if (settingsOpen) providerUsagePoller.start();
    else providerUsagePoller.stop();
  }

  $: consoleEntries = (() => {
    const entries: ConsoleEntry[] = [];
    const seen = new Set<string>();

    const push = (label: string, lines: string[] | undefined | null, tone: ConsoleEntry["tone"]) => {
      const scoped: ConsoleEntry[] = [];
      appendEntries(scoped, label, lines, tone);
      for (const entry of scoped) {
        const key = `${entry.label}:${entry.message}`;
        if (!seen.has(key)) {
          seen.add(key);
          entries.push(entry);
        }
      }
    };

    if ($lastError.trim()) {
      push("API", [$lastError], "error");
    }

    push("Runtime", $diagnostics?.recent_errors, "error");

    if ($activeTab === "portfolio") {
      push("Portfolio", $portfolioSnapshot?.warnings, "warning");
      push("Performance", $portfolioPerformance?.warnings, "warning");
    } else if ($activeTab === "sitrep") {
      push("News", $newsFeed?.warnings, "warning");
      push("Research Overview", $researchOverview?.warnings, "warning");
      push("Macro", $macroSnapshot?.warnings, "warning");
      push("Commodities", $commoditiesWorkspace?.warnings, "warning");
      push("Coverage", $commoditiesWorkspace?.coverage.caveats, "warning");
      push("Prediction", $predictionMarketScreener?.warnings, "warning");
    } else if ($activeTab === "ideas") {
      push("Ideas", $ideaList?.storage_warnings.map((warning) => warning.message), "warning");
    } else if ($activeTab === "equity_research") {
      push("Equity Research", $researchResult?.warnings, "warning");
      push("Equity Overview", $researchOverview?.warnings, "warning");
    } else if ($activeTab === "strategy_lab") {
      push("Strategy Lab", $strategyLabResult?.warnings, "warning");
      push("Strategy Composition", $strategyLabComposition?.warnings, "warning");
      push("Strategy Compare", $researchCompareResult?.warnings, "warning");
    } else if ($activeTab === "macro") {
      push("Macro", $macroSnapshot?.warnings, "warning");
    } else if ($activeTab === "commodities") {
      push("Commodities", $commoditiesWorkspace?.warnings, "warning");
      push("Coverage", $commoditiesWorkspace?.coverage.caveats, "warning");
    } else if ($activeTab === "prediction_markets") {
      push("Prediction", $predictionMarketDetail ? $predictionMarketWallet?.warnings : [], "warning");
      push("Calibration", $predictionMarketCalibration?.warnings, "warning");
    } else if ($activeTab === "crypto") {
      push("Crypto", $cryptoWorkspace?.warnings, "warning");
      push("Liquidity", $cryptoLiquidity?.warnings, "warning");
    } else if ($activeTab === "fundamentals") {
      push("Fundamentals", $fundamentalsOverview?.warnings, "warning");
      push("Financials", $fundamentalsFinancials?.warnings, "warning");
      push("DCF", $fundamentalsDcfModel?.warnings, "warning");
      push("Peers", $fundamentalsPeers?.warnings, "warning");
      push("Reverse", $fundamentalsReverseValuation?.warnings, "warning");
      push("Reference", $fundamentalsReference?.warnings, "warning");
      push("Provider", $fundamentalsReference?.provider_warnings, "warning");
    } else if ($activeTab === "maritime") {
      push("Sealanes", $maritimeWorkspace?.warnings, "warning");
      push("Coverage", $maritimeWorkspace?.coverage.caveats, "warning");
    } else if ($activeTab === "risk") {
      push("Risk", $riskResult?.warnings, "warning");
    } else {
      push("Options", $ivSurface?.warnings, "warning");
      push("Session", $ivSession?.messages, "info");
      push("Options", $ivSurface?.messages, "info");
    }

    return entries;
  })();

  async function enterWorkspace(mode: WorkspaceMode) {
    workspaceMode = mode;
    sidebarOpen = false;
    copilotOpen = false;
    settingsOpen = false;
    activeTab.set(getWorkspaceHomeTab(mode));
    await hydrateTab(getWorkspaceHomeTab(mode));
  }

  async function switchWorkspace(mode: WorkspaceMode) {
    if (workspaceMode === mode) {
      if (mode === "research") {
        void loadSitrepContext();
      }
      activeTab.set(getWorkspaceHomeTab(mode));
      dismissSurfaces();
      return;
    }
    await enterWorkspace(mode);
  }

  function selectSharedEquity(symbol: string, label?: string | null, sourceTab: TabId | null = $activeTab) {
    return setSharedEquitySelection(symbol, { label, sourceTab });
  }

  function sharedEquitySymbol() {
    return $sharedEquitySelection?.symbol.trim().toUpperCase() || null;
  }

  function handoffErrorMessage(error: unknown) {
    return error instanceof Error ? error.message : String(error);
  }

  const riskHandoffController = createRiskHandoffController({
    getActiveTab: () => $activeTab,
    getStrategyLabResearchBook: () => $strategyLabResearchBook,
    getResearchResult: () => $researchResult,
    setActiveTab: (tab) => activeTab.set(tab),
    computeRisk,
    onRunningChange: (running) => {
      riskHandoffRunning = running;
    },
    onError: (error) => {
      const message = `Risk handoff failed: ${handoffErrorMessage(error)}`;
      console.error("[Risk handoff]", error);
      lastError.set(message);
    }
  });

  function researchResultMatchesSingleEquity(symbol: string) {
    const normalizedSymbol = symbol.trim().toUpperCase();
    return (
      $researchResult?.scope_type === "single_ticker" &&
      ($researchResult.primary_symbol ?? $researchResult.snapshot?.positions[0]?.symbol ?? "")
        .trim()
        .toUpperCase() === normalizedSymbol
    );
  }

  function sitrepLookbackDays(timeframe: string | null | undefined) {
    return ({ "1M": 30, "3M": 90, "6M": 180, "1Y": 365, MAX: 1825 } as Record<string, number>)[
      (timeframe ?? "").trim().toUpperCase()
    ] ?? $researchDraft.lookbackDays;
  }

  async function ensureSingleEquityResearch(
    symbol: string,
    timeframe?: string | null,
    basis?: { lookbackDays?: number | null; benchmarkSymbol?: string | null }
  ) {
    const normalizedSymbol = symbol.trim().toUpperCase();
    if (!normalizedSymbol) {
      return;
    }
    // Un pin de idea trae el lookback y el benchmark exactos de su análisis; prevalecen sobre la ventana.
    const lookbackDays = basis?.lookbackDays ?? sitrepLookbackDays(timeframe);
    const benchmarkSymbol =
      basis?.benchmarkSymbol?.trim().toUpperCase() || $researchDraft.benchmarkSymbol.trim().toUpperCase() || "SPY";
    setResearchDraft({
      ...$researchDraft,
      scopeType: "single_ticker",
      primarySymbol: normalizedSymbol,
      benchmarkSymbol,
      lookbackDays
    });
    if (researchResultMatchesSingleEquity(normalizedSymbol) && !timeframe && !basis) {
      return;
    }
    await runResearch({
      scopeType: "single_ticker",
      primarySymbol: normalizedSymbol,
      benchmarkSymbol,
      lookbackDays
    });
  }

  /** Lookback y benchmark guardados por un pin de Equity Research (ausentes en pins anteriores). */
  function equityResearchBasisFromHandoff(handoff: CrossTabHandoffEnvelope) {
    const days = Number(copilotHandoffId(handoff, ["lookback_days"]));
    const benchmark = copilotHandoffId(handoff, ["benchmark"]);
    if (!(Number.isInteger(days) && days > 0) && !benchmark) return undefined;
    return { lookbackDays: Number.isInteger(days) && days > 0 ? days : null, benchmarkSymbol: benchmark };
  }

  async function applySharedEquityToTab(tab: TabId) {
    const symbol = sharedEquitySymbol();
    if (!symbol) {
      return false;
    }

    if (tab === "equity_research") {
      // Preserve an in-progress synthetic basket: returning to Equity Research must not
      // replace the active scope with the focal single ticker (usability audit P1).
      if (
        $researchDraft.scopeType === "synthetic_portfolio" ||
        $researchResult?.scope_type === "synthetic_portfolio"
      ) {
        return false;
      }
      equityResearchMode = "scope_analysis";
      await ensureSingleEquityResearch(symbol);
      return true;
    }

    if (tab === "fundamentals") {
      const response = await loadFundamentalsSearch({ query: symbol });
      const exactMatch = response?.results?.some((result) => result.ticker.trim().toUpperCase() === symbol) ?? false;
      if (exactMatch && ($selectedFundamentalsTicker !== symbol || !$fundamentalsOverview)) {
        await selectFundamentalsCompany(symbol);
      }
      return exactMatch;
    }

    if (tab === "risk") {
      await ensureSingleEquityResearch(symbol);
      const request = buildRiskRequestFromResearch($researchResult);
      if (request) {
        await computeRisk(request);
      }
      return true;
    }

    if (tab === "iv") {
      ivRequestedSymbol = symbol;
      await loadIvSurface({
        symbol,
        marketDataMode: $systemStatus?.market_data_mode ?? "delayed",
        waitSeconds: 60,
        depthPreset: "max"
      });
      await loadIvSession();
      return true;
    }

    return false;
  }

  async function selectTab(tab: TabId | "research") {
    if (!workspaceMode) {
      return;
    }
    const nextTab = normalizeAppTabId(tab);
    if (!isWorkspaceTab(workspaceMode, nextTab)) {
      resetNavigationSearch();
      return;
    }

    resetNavigationSearch();
    dismissSurfaces();
    activeTab.set(nextTab);
    if (nextTab !== "copilot") {
      copilotContextTab = nextTab;
    }

    // Retained snapshots do not hydrate or mutate the live owning-tab draft.
    if (retainedWorkingEvidence?.owning_tab === nextTab) return;

    if (nextTab === "sitrep") {
      await loadSitrepContext();
    } else if (nextTab === "ideas") {
      await loadIdeasWorkspace();
    } else if (nextTab === "copilot") {
      await handleLoadCopilotWorkspaceState();
    } else if (nextTab === "equity_research") {
      if (await applySharedEquityToTab(nextTab)) {
        return;
      }
      if (!$researchOverview) {
        await loadResearchOverview();
      }
      if (!$savedResearchItems.length) {
        await loadSavedResearch();
      }
    } else if (nextTab === "strategy_lab") {
      if (!$savedResearchItems.length) {
        await loadSavedResearch();
      }
    } else if (nextTab === "macro") {
      // A SITREP workspace load fans out the snapshot alone, so check the
      // divergence/event stores too before skipping the full Macro bundle.
      if (!$macroSnapshot || !$macroDivergences || !$macroEvents) {
        await loadMacroWorkspace();
      }
    } else if (nextTab === "commodities") {
      await loadCommoditiesWorkspace({ mode: commoditiesMode });
    } else if (nextTab === "prediction_markets") {
      // Saved research is server-side now, so it has to be fetched (and the
      // one-time local migration run) before the view can render a watchlist.
      await Promise.all([
        $predictionSavedResearch ? Promise.resolve(null) : loadPredictionSavedResearch(),
        loadPredictionMarketScreener()
      ]);
    } else if (nextTab === "crypto") {
      await loadCryptoWorkspace();
    } else if (nextTab === "fundamentals") {
      if (await applySharedEquityToTab(nextTab)) {
        return;
      }
      await loadFundamentalsSearch({
        query: $selectedFundamentalsTicker ?? undefined
      });
    } else if (nextTab === "maritime") {
      await loadMaritimeWorkspace({ mode: maritimeMode });
    } else if (nextTab === "risk") {
      if (sharedEquityFeedsRisk(workspaceMode)) {
        await applySharedEquityToTab(nextTab);
      }
    } else if (nextTab === "iv") {
      if (await applySharedEquityToTab(nextTab)) {
        return;
      }
      const autoLoaded = await loadResearchIvContext();
      if (!autoLoaded) {
        await loadIvSession();
      }
    }
  }

  async function openRiskFromResearch() {
    await riskHandoffController.open();
  }

  async function runResearchFromView(options: Parameters<typeof runResearch>[0]) {
    if (options.scopeType === "single_ticker" && options.primarySymbol) {
      selectSharedEquity(options.primarySymbol, null, "equity_research");
    }
    await runResearch(options);
  }

  async function selectFundamentalsCompanyFromView(
    ticker: string,
    options?: Parameters<typeof selectFundamentalsCompany>[1]
  ) {
    selectSharedEquity(ticker, null, "fundamentals");
    await selectFundamentalsCompany(ticker, options);
  }

  async function handleOpenCopilotWorkingAnalysis(analysis: CopilotWorkingAnalysis) {
    const target = resolveWorkingAnalysisTarget(analysis);
    if (!target) {
      return;
    }
    const materialized = await materializeCopilotWorkingAnalysis(target.analysisId);
    if (!materialized) {
      return;
    }
    if ("retainedEvidence" in target) {
      retainedWorkingEvidence = materialized;
      workspaceMode = "research";
      if (target.tab === "macro") macroContext.update(current => ({ ...current, mode: "snapshot" }));
      else if (target.tab === "crypto") cryptoMode = "deep_dive";
      else if (target.tab === "commodities") commoditiesMode = "curves_spreads";
      else if (target.tab === "equity_research") equityResearchMode = "scope_analysis";
      else if (target.tab === "strategy_lab") strategyLabMode = "backtest_analyze";
      await selectTab(target.tab);
      return;
    }
    retainedWorkingEvidence = null;
    if (target.tab === "equity_research") {
      researchWorkingAnalysis = materialized;
      equityResearchMode = "scope_analysis";
      workspaceMode = "research";
    } else if (target.tab === "fundamentals") {
      fundamentalsWorkingAnalysis = materialized;
      fundamentalsMode = target.mode;
      workspaceMode = "research";
      selectSharedEquity(
        target.ticker,
        String(analysis.entity.label ?? target.ticker),
        "copilot"
      );
    } else if (target.tab === "risk") {
      riskWorkingAnalysis = materialized;
      riskMode = target.mode;
      workspaceMode = "research";
    } else if (target.tab === "iv") {
      optionsWorkingAnalysis = materialized;
      optionsMode = target.mode;
      ivRequestedSymbol = target.symbol;
      workspaceMode = "research";
      selectSharedEquity(
        target.symbol,
        String(analysis.entity.label ?? target.symbol),
        "copilot"
      );
    } else if (target.tab === "prediction_markets") {
      predictionWorkingAnalysis = materialized;
      predictionMarketsMode = "compare";
      workspaceMode = "research";
    } else if (target.tab === "strategy_lab" && target.mode === "composer") {
      strategyLabWorkingAnalysis = materialized;
      strategyLabMode = "composer";
      workspaceMode = "research";
    } else {
      await openMaterializedResearchScript({
        scriptId: target.scriptId,
        revisionId: target.revisionId,
        selectedRunId: target.selectedRunId
      });
      strategyLabMode = "script";
      workspaceMode = "research";
    }
    await selectTab(target.tab);
  }

  async function handleDiscardCopilotWorkingAnalysis(analysis: CopilotWorkingAnalysis) {
    const discarded = await discardCopilotWorkingAnalysis(analysis.analysis_id);
    if (discarded && retainedWorkingEvidence?.analysis_id === discarded.analysis_id) retainedWorkingEvidence = null;
    if (discarded && researchWorkingAnalysis?.analysis_id === discarded.analysis_id) researchWorkingAnalysis = null;
    if (
      discarded &&
      fundamentalsWorkingAnalysis?.analysis_id === discarded.analysis_id
    ) {
      fundamentalsWorkingAnalysis = null;
    }
    if (discarded && riskWorkingAnalysis?.analysis_id === discarded.analysis_id) {
      riskWorkingAnalysis = null;
    }
    if (discarded && optionsWorkingAnalysis?.analysis_id === discarded.analysis_id) {
      optionsWorkingAnalysis = null;
    }
    if (discarded && strategyLabWorkingAnalysis?.analysis_id === discarded.analysis_id) {
      strategyLabWorkingAnalysis = null;
    }
    if (discarded && predictionWorkingAnalysis?.analysis_id === discarded.analysis_id) {
      predictionWorkingAnalysis = null;
    }
  }

  async function openIvFromResearch() {
    activeTab.set("iv");
    const autoLoaded = await loadResearchIvContext();
    if (!autoLoaded) {
      await loadIvSession();
    }
  }

  async function handleLoadIvSurface(options: NonNullable<Parameters<typeof loadIvSurface>[0]>) {
    if (typeof options !== "string") {
      ivRequestedSymbol = options.symbol.trim().toUpperCase();
    } else {
      ivRequestedSymbol = options.trim().toUpperCase();
    }
    await loadIvSurface(options);
  }

  async function openStrategyLabFromEquityResearch() {
    workspaceMode = "research";
    activeTab.set("strategy_lab");
    strategyLabMode = "composer";
    if (!$savedResearchItems.length) {
      await loadSavedResearch();
    }
  }

  async function handleStrategyLabHandoff(
    handoff: StrategyLabHandoffEnvelope,
    options: { open?: boolean } = {}
  ) {
    if (options.open) {
      enqueueAndOpenStrategyLab(handoff);
      workspaceMode = "research";
      strategyLabMode = "composer";
      await selectTab("strategy_lab");
      await resolvePendingStrategyLabHandoffs();
      return;
    }
    enqueueStrategyLabHandoff(handoff);
    consoleEntries = [
      {
        label: "Strategy Lab",
        message: `${handoff.selected_entity.label} queued for Strategy Lab.`,
        tone: "action" as const
      },
      ...consoleEntries
    ].slice(0, 12);
  }

  async function loadResearchIvContext() {
    if (workspaceMode !== "research") {
      return false;
    }
    const request = buildIvRequestFromResearch($researchResult, $systemStatus?.market_data_mode);
    if (!request) {
      return false;
    }
    ivRequestedSymbol = request.symbol;
    await loadIvSurface(request);
    await loadIvSession();
    return true;
  }

  async function handleConnectionToggle() {
    const nextStatus = await toggleConnection();
    if (nextStatus?.connection.connected) {
      await loadPortfolioSnapshot();
    }
    await loadDiagnostics();
    if (workspaceMode != null && $activeTab === "iv") {
      await loadIvSession();
    }
  }

  async function handleMarketDataModeChange(mode: string) {
    await setMarketDataMode(mode);
    await loadDiagnostics();
    if (workspaceMode != null && $activeTab === "iv") {
      await loadIvSession();
    }
  }

  async function handleBaseCurrencyChange(currency: string) {
    const response = await setBaseCurrency(currency);
    if (!response) {
      return;
    }
    await loadDiagnostics();
    if (workspaceMode === "portfolio" && ($systemStatus?.mock_mode || $systemStatus?.connection.connected)) {
      await loadPortfolioSnapshot();
    }
  }

  async function handleRefreshWorkspace() {
    await Promise.allSettled([refreshSystemStatus(), loadDiagnostics(), loadProviderUsage()]);

    if (workspaceMode === "portfolio" && ($activeTab === "portfolio" || $activeTab === "risk")) {
      await loadPortfolioSnapshot();
    }

    if ($activeTab === "equity_research" && equityResearchMode === "overview") {
      await loadResearchOverview({ forceRefresh: true });
    }

    if ($activeTab === "sitrep") {
      await loadSitrepContext({ forceRefresh: true });
    }

    if ($activeTab === "ideas") {
      await loadIdeasWorkspace();
    }

    if ($activeTab === "prediction_markets") {
      // Reutiliza los filtros visibles del screener y relee el contrato abierto.
      await refreshPredictionMarketScreener();
    }

    if ($activeTab === "crypto") {
      await loadCryptoWorkspace({ forceRefresh: true });
    }

    if ($activeTab === "fundamentals") {
      await loadFundamentalsSearch({
        query: $selectedFundamentalsTicker ?? undefined,
        forceRefresh: true
      });
    }

    if ($activeTab === "maritime") {
      await loadMaritimeWorkspace({ mode: maritimeMode, forceRefresh: true });
    }

    if ($activeTab === "macro") {
      await loadMacroWorkspace({ forceRefresh: true });
    }

    if ($activeTab === "commodities") {
      await loadCommoditiesWorkspace({ mode: commoditiesMode, forceRefresh: true });
    }

    if ($activeTab === "iv") {
      if (workspaceMode === "research") {
        const autoLoaded = await loadResearchIvContext();
        if (!autoLoaded) {
          await loadIvSession();
        }
      } else {
        await loadIvSession();
      }
    }
  }

  async function handleChangeView() {
    workspaceMode = null;
    diagnosticsOpen = false;
    sidebarOpen = false;
    copilotOpen = false;
    settingsOpen = false;
  }

  async function handleToggleDiagnostics() {
    diagnosticsOpen = !diagnosticsOpen;
    if (diagnosticsOpen) {
      return await loadDiagnostics();
    }
    return { success: true };
  }

  async function handleRunDiagnostics() {
    const result = await runDiagnosticsAction();
    await loadDiagnostics();
    return result;
  }

  async function handleForceSubscribe() {
    const result = await forceAccountSubscribe();
    if (result?.success) {
      await loadPortfolioSnapshot();
    }
    await loadDiagnostics();
    return result;
  }

  async function handleClearHistory() {
    const result = await clearPortfolioHistory();
    await loadDiagnostics();
    return result;
  }

  function startIvPolling() {
    ivSessionPoller?.start();
  }

  function stopIvPolling() {
    ivSessionPoller?.stop();
    cancelIvSessionRequest();
  }

  function handleToggleSidebar() {
    if (workspaceMode == null) {
      return;
    }
    const nextOpen = !sidebarOpen;
    sidebarOpen = nextOpen;
    if (nextOpen) {
      copilotOpen = false;
      settingsOpen = false;
    }
  }

  function handleToggleSettings() {
    const nextOpen = !settingsOpen;
    settingsOpen = nextOpen;
    if (nextOpen) {
      sidebarOpen = false;
      copilotOpen = false;
      void loadProviderUsage();
      void loadCopilotDiagnostics();
    }
  }

  function handleClearSelectedPortfolio() {
    if ($researchResult?.scope_type === "synthetic_portfolio") {
      researchResult.set(null);
      return;
    }
    clearPortfolioSnapshot();
  }

  function handleToggleCopilot() {
    if (workspaceMode == null) {
      return;
    }
    const nextOpen = !copilotOpen;
    copilotOpen = nextOpen;
    if (nextOpen) {
      sidebarOpen = false;
      settingsOpen = false;
    }
  }

  function handleToggleSynthesisScope(domain: CopilotBaseDomain) {
    if (selectedSynthesisDomains.includes(domain)) {
      selectedSynthesisDomains = selectedSynthesisDomains.filter((item) => item !== domain);
      return;
    }
    selectedSynthesisDomains = [...selectedSynthesisDomains, domain];
  }

  function dismissSurfaces() {
    sidebarOpen = false;
    copilotOpen = false;
    settingsOpen = false;
  }

  function resetNavigationSearch() {
    navigationSearchResetToken += 1;
  }

  // `outputBudget` solo lo envía Continue tras un corte por max_output_tokens (GUA-20261021-6).
  async function handleGenerateCopilot(
    prompt = "",
    selectedProfile?: CopilotProfile,
    retryOptions: { outputBudget?: "standard" | "expanded" } = {}
  ) {
    if (!copilotSurface.supported || !copilotSurface.domain) {
      return null;
    }
    return loadCopilotResearchCard(copilotSurface.domain, prompt, {
      workspaceMode,
      synthesisDomains:
        copilotSurface.domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
      outputBudget: retryOptions.outputBudget,
    });
  }

  async function handleRunOperatorCopilot(
    prompt = "",
    selectedProfile?: CopilotProfile,
    retryOptions: { outputBudget?: "standard" | "expanded" } = {}
  ) {
    if (!copilotSurface.supported || !copilotSurface.domain) {
      return null;
    }
    return executeCopilotOperatorPlan(copilotSurface.domain, prompt, {
      workspaceMode,
      synthesisDomains:
        copilotSurface.domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
      outputBudget: retryOptions.outputBudget,
    });
  }

  async function handleOpenShelfInCopilot(
    thread: CopilotThreadState,
    role: "research_agent" | "research_operator",
    selectedProfile: CopilotProfile
  ) {
    const promotion = await promoteCopilotShelfThread(thread, {
      selectedScopeDomains: copilotSurface.selectedScopeDomains,
      role,
      selectedProfile
    });
    if (!promotion || !["promoted", "already_promoted"].includes(promotion.status)) {
      return promotion;
    }
    copilotOpen = false;
    await selectTab("copilot");
    const detail = await loadCopilotSession(promotion.source_session_id, { makeActive: true });
    restoreCopilotScopeFromSession(detail);
    return promotion;
  }

  async function handleGenerateCopilotWorkspace(
    domain: CopilotDomain,
    prompt = "",
    selectedProfile?: CopilotProfile
  ) {
    return streamCopilotResearchCard(domain, prompt, {
      workspaceMode,
      synthesisDomains: domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
    });
  }

  async function handlePlanCopilotWorkspace(
    domain: CopilotDomain,
    prompt = "",
    selectedProfile?: CopilotProfile
  ) {
    return loadCopilotResearchPlan(domain, prompt, {
      workspaceMode,
      synthesisDomains: domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
    });
  }

  async function handleOperatorPlanCopilotWorkspace(
    domain: CopilotDomain,
    prompt = "",
    selectedProfile?: CopilotProfile
  ) {
    return loadCopilotOperatorPlan(domain, prompt, {
      workspaceMode,
      synthesisDomains: domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
    });
  }

  async function handleRunOperatorCopilotWorkspace(
    domain: CopilotDomain,
    prompt = "",
    selectedProfile?: CopilotProfile
  ) {
    return executeCopilotOperatorPlan(domain, prompt, {
      workspaceMode,
      synthesisDomains: domain === "synthesis" ? selectedSynthesisDomains : undefined,
      activeTabId: $activeTab,
      selectedProfile,
    });
  }

  async function handleConfirmCopilotMutation(mutation: CopilotDraftMutation) {
    return confirmCopilotMutation(mutation);
  }

  async function handleRejectCopilotMutation(mutation: CopilotDraftMutation) {
    return rejectCopilotMutation(mutation);
  }

  async function handleArchiveCopilotSession(sessionId: string) {
    return archiveCopilotSession(sessionId);
  }

  async function handleRestoreCopilotSession(sessionId: string) {
    return restoreCopilotSession(sessionId);
  }

  async function handleRenameCopilotSession(
    sessionId: string,
    title: string,
    expectedUpdatedAt?: string | null
  ) {
    return renameCopilotSession(sessionId, title, expectedUpdatedAt);
  }

  async function handleDeleteCopilotSession(sessionId: string) {
    return deleteCopilotSession(sessionId);
  }

  async function handleNewCopilotSession() {
    // The session is created server-side first, so selecting it cannot 404 into
    // an existing conversation.
    const created = await startNewCopilotSession();
    if (created == null) {
      return null;
    }
    preserveOptionsHandoffScope = false;
    await loadCopilotSessions();
    await loadCopilotStorageStatus();
    await loadCopilotDiagnostics();
    return created;
  }

  async function handleLoadCopilotSessionsFiltered(options: { includeArchived?: boolean; search?: string } = {}) {
    return loadCopilotSessions(options);
  }

  async function handleSelectCopilotSession(sessionId: string) {
    const detail = await loadCopilotSession(sessionId, { makeActive: true });
    if (detail) preserveOptionsHandoffScope = false;
    restoreCopilotScopeFromSession(detail);
    return detail;
  }

  function restoreCopilotScopeFromSession(detail: typeof $activeCopilotSession) {
    // An explicit Options handoff owns the next composer context. Loading or
    // refreshing an older conversation must not silently replace that scope.
    // Explicit conversation selection/New chat releases this override.
    if (preserveOptionsHandoffScope) return;
    const latestTurn = detail?.turns[detail.turns.length - 1];
    if (!latestTurn?.selected_scope_domains.length) return;
    const available = new Set(
      synthesisScopeOptions
        .map((option) => option.domain)
        .filter((domain): domain is CopilotBaseDomain => domain != null && optionDomainSupported(domain))
    );
    const restored = latestTurn.selected_scope_domains.filter(
      (domain): domain is CopilotBaseDomain => available.has(domain as CopilotBaseDomain)
    );
    if (restored.length) {
      selectedSynthesisDomains = restored;
    }
  }

  function optionDomainSupported(domain: CopilotBaseDomain) {
    return synthesisScopeOptions.some((option) => option.domain === domain && option.supported);
  }

  async function handleSendToCopilot(handoff: CrossTabHandoffEnvelope) {
    const sourceTab = normalizeAppTabId(handoff.source_tab as TabId | "research");
    preserveOptionsHandoffScope = sourceTab === "iv";
    if (preserveOptionsHandoffScope) selectedSynthesisDomains = ["iv"];
    latestCopilotHandoff = handoff;
    if (isWorkspaceTab("research", sourceTab) || isWorkspaceTab("portfolio", sourceTab)) {
      copilotContextTab = sourceTab;
    }
    workspaceMode = "research";
    activeTab.set("copilot");
    copilotOpen = false;
    sidebarOpen = false;
    settingsOpen = false;
    await handleLoadCopilotWorkspaceState();
  }

  function copilotHandoffId(handoff: CrossTabHandoffEnvelope, keys: string[]) {
    for (const key of keys) {
      const value = handoff.normalized_ids[key];
      if (value?.trim()) return value.trim();
    }
    return null;
  }

  function copilotHandoffMetadata(
    handoff: CrossTabHandoffEnvelope,
    key: string
  ) {
    const value = handoff.selected_entity?.metadata?.[key];
    return typeof value === "string" && value.trim() ? value.trim() : null;
  }

  function copilotHandoffEquitySymbol(handoff: CrossTabHandoffEnvelope) {
    return (
      copilotHandoffId(handoff, ["symbol", "ticker", "equity_symbol"]) ??
      copilotHandoffMetadata(handoff, "symbol") ??
      copilotHandoffMetadata(handoff, "ticker") ??
      (handoff.selected_entity?.entity_type.includes("equity")
        ? handoff.selected_entity.normalized_id
        : null)
    );
  }

  async function handleOpenCopilotSource(source: CopilotSourceRef) {
    // I5: una fuente de Ideas abre la idea concreta.
    const ideaSourceId = source.navigation_tab === "ideas" ? source.navigation_context?.idea_id : null;
    if (ideaSourceId) {
      requestOpenIdea(ideaSourceId);
      return;
    }
    const externalUrl = validatedExternalSourceUrl(source.url);
    if (externalUrl) {
      await openExternalUrl(externalUrl);
      return;
    }
    const handoff = buildCopilotSourceHandoff(source, latestCopilotHandoff);
    if (!handoff) {
      return;
    }
    await openHandoffEnvelope(handoff);
  }

  /**
   * Open a cross-tab handoff envelope in its target tab and mode, on the
   * entity and lens it names. Shared by Copilot source links and by Ideas,
   * which reopens a pin (or a promoted follow-up) where it was captured.
   */
  async function openHandoffEnvelope(handoff: CrossTabHandoffEnvelope) {
    const targetTab = normalizeAppTabId(handoff.intended_target_tab as TabId | "research");
    if (!workspaceMode || !isWorkspaceTab(workspaceMode, targetTab)) {
      workspaceMode = targetTab === "portfolio" ? "portfolio" : "research";
    }
    if (!isWorkspaceTab(workspaceMode, targetTab)) {
      return;
    }

    const equitySymbol = copilotHandoffEquitySymbol(handoff);
    if (equitySymbol && ["equity_research", "fundamentals", "risk", "iv"].includes(targetTab)) {
      selectSharedEquity(equitySymbol, handoff.selected_entity?.label ?? null, "copilot");
    }

    await selectTab(targetTab);

    if (targetTab === "equity_research" && equitySymbol) {
      await ensureSingleEquityResearch(
        equitySymbol,
        handoff.selected_timeframe?.label,
        equityResearchBasisFromHandoff(handoff)
      );
    } else if (targetTab === "macro") {
      const mode = (handoff.intended_target_mode ?? "snapshot") as MacroContextState["mode"];
      await loadMacroWorkspace({
        mode,
        timeframe: handoff.selected_timeframe?.label as MacroContextState["timeframe"] | undefined,
        // Los follow-ups de Sitrep promovidos guardan región y tema en normalized_ids, sin entidad.
        region: (copilotHandoffMetadata(handoff, "region") ??
          copilotHandoffId(handoff, ["region"])) as MacroContextState["region"] | undefined,
        theme: (copilotHandoffMetadata(handoff, "lens") ??
          copilotHandoffMetadata(handoff, "theme") ??
          copilotHandoffId(handoff, ["theme", "lens"])) as MacroContextState["theme"] | undefined
      });
      return;
    } else if (targetTab === "commodities") {
      const mode = (handoff.intended_target_mode ?? "overview") as CommodityMode;
      commoditiesMode = mode;
      await loadCommoditiesWorkspace({
        mode,
        selectedInstrumentId:
          copilotHandoffId(handoff, ["commodity_id", "instrument_id"]) ??
          handoff.selected_entity?.normalized_id ??
          undefined
      });
      return;
    } else if (targetTab === "maritime") {
      // La pestaña ya está seleccionada; solo se fija el enfoque (GUA-20261021-7).
      maritimeFocusRequest = maritimeFocusFromHandoff({ ...handoff, intended_target_tab: "maritime" });
      maritimeMode =
        maritimeFocusRequest?.lens ?? ((handoff.intended_target_mode ?? "live_map") as MaritimeMode);
      await loadMaritimeWorkspace({ mode: maritimeMode });
      return;
    } else if (targetTab === "prediction_markets") {
      const marketId =
        copilotHandoffId(handoff, ["market_id", "prediction_market_id"]) ??
        handoff.selected_entity?.normalized_id;
      // An inbound contract belongs on the contract surface; the screener is a
      // list, not an answer to "show me this market".
      predictionMarketsMode = (handoff.intended_target_mode ??
        (marketId ? "contract" : "screener")) as PredictionMarketsMode;
      // A pin carries the history range it was read over; reopen on the same lens.
      const range = handoff.selected_timeframe?.label?.trim().toLowerCase();
      const knownRange = (["1d", "1w", "1m", "3m", "6m", "1y", "max"] as const).find((candidate) => candidate === range);
      if (knownRange) predictionHistoryRange.set(knownRange);
      if (marketId) await selectPredictionMarket(marketId, knownRange ? { range: knownRange } : {});
      return;
    } else if (targetTab === "crypto") {
      const tokenId =
        copilotHandoffId(handoff, ["token_id", "crypto_token_id"]) ??
        handoff.selected_entity?.normalized_id;
      if (tokenId) await selectCryptoToken(tokenId);
    }

    if (handoff.intended_target_mode) {
      await selectModeById(targetTab, handoff.intended_target_mode);
    }
  }

  // ── Ideas (Workstream 12, I1 and I2) ────────────────────────────────────
  async function loadIdeasWorkspace() {
    await Promise.all([loadIdeas(), loadIdeaNotifications(), ensureIdeaObservables()]);
    const selected = $selectedIdeaId;
    if (selected) {
      await evaluateOnOpen(await loadIdea(selected));
    } else if (ideasMode === "idea") {
      ideasMode = "board";
    }
  }

  /** Opening an active idea evaluates its on-open criteria (and any never evaluated). */
  async function evaluateOnOpen(idea: Idea | null) {
    if (!idea || idea.status !== "active") return;
    if (!idea.criteria.some((criterion) => criterion.cadence === "on_open" || criterion.state === "pending")) return;
    await evaluateIdea(idea.idea_id, "open");
  }

  async function openIdea(ideaId: string) {
    workspaceMode = "research";
    ideasMode = "idea";
    // Mientras carga la idea pedida no se muestra la anterior (con Edit/Archive/Delete activos).
    if ($activeIdea?.idea_id !== ideaId) activeIdea.set(null);
    selectedIdeaId.set(ideaId);
    if ($activeTab !== "ideas") {
      await selectTab("ideas");
    } else {
      await evaluateOnOpen(await loadIdea(ideaId));
    }
  }

  async function saveIdeaCriterion(ideaId: string, criterionId: string | null, payload: IdeaCriterionPayload) {
    const result = criterionId ? await updateCriterion(ideaId, criterionId, payload) : await addCriterion(ideaId, payload);
    return Boolean(result);
  }

  async function acknowledgeIdeaCriterion(ideaId: string, criterionId: string) {
    const idea = await acknowledgeCriterion(ideaId, criterionId);
    if (!idea) await loadIdeaNotifications();
    return idea;
  }

  $: if ($ideaOpenRequest) {
    const request = $ideaOpenRequest;
    ideaOpenRequest.set(null);
    void openIdea(request.ideaId);
  }

  // Sitrep marks follow-ups that already became ideas, so it needs the board once.
  $: if (workspaceMode === "research" && $activeTab === "sitrep") void ensureIdeasLoaded();

  $: promotedFollowUps = Object.fromEntries(
    $sitrepFollowUps
      .map((followUp) => [followUp.id, findPromotedIdea($ideaSummaries, followUp.id)?.idea_id ?? null] as const)
      .filter(([, ideaId]) => ideaId != null)
  ) as Record<string, string>;

  /** "Promote to idea": carry the follow-up's title, note and handoff across; the follow-up stays. */
  // Promociones en curso por follow-up: un doble clic reutiliza la misma petición en vez de crear dos ideas.
  const promotionsInFlight = new Map<string, Promise<string | null>>();

  async function promoteSitrepFollowUp(followUp: SitrepFollowUp) {
    let pending = promotionsInFlight.get(followUp.id);
    if (!pending) {
      pending = (async () => {
        await loadIdeas();
        const existing = findPromotedIdea($ideaSummaries, followUp.id);
        return existing?.idea_id ?? (await createIdea(buildPromotePayload(followUp)))?.idea_id ?? null;
      })();
      promotionsInFlight.set(followUp.id, pending);
      void pending.finally(() => promotionsInFlight.delete(followUp.id));
    }
    const ideaId = await pending;
    if (ideaId) {
      await openIdea(ideaId);
    }
  }

  async function handleFundamentalsRelatedTab(
    target: "equity_research" | "risk" | "iv",
    ticker: string,
    label: string
  ) {
    setSharedEquitySelection(ticker, { label, sourceTab: "fundamentals" });
    await selectTab(target);
  }

  async function handleLoadCopilotWorkspaceState() {
    await loadCopilotSessions();
    const detail = await loadActiveCopilotSession();
    restoreCopilotScopeFromSession(detail);
    await Promise.allSettled([loadCopilotStorageStatus(), loadCopilotDiagnostics()]);
  }

  async function handleOpenKeyBindings() {
    settingsOpen = false;
    await openKeyBindingsWindow();
  }

  function handleTabReorder(draggedTabId: TabId, dropIndex: number) {
    if (!workspaceMode) {
      return;
    }
    reorderWorkspaceTab(workspaceMode, draggedTabId, dropIndex);
  }

  function handleResetTabOrder() {
    if (!workspaceMode) {
      return;
    }
    resetWorkspaceTabOrder(workspaceMode);
  }

  function getNumberShortcutIndex(event: KeyboardEvent) {
    if (/^[1-9]$/.test(event.key)) {
      return Number(event.key);
    }
    const codeMatch = /^(?:Digit|Numpad)([1-9])$/.exec(event.code);
    return codeMatch ? Number(codeMatch[1]) : null;
  }

  async function selectModeByShortcutIndex(shortcutIndex: number) {
    const nextMode = getModeByShortcutIndex($activeTab, shortcutIndex);
    if (!nextMode) {
      return false;
    }

    return selectModeById($activeTab, nextMode.id);
  }

  async function selectModeById(tabId: TabId, modeId: string) {
    if (!getTabModes(tabId).some((mode) => mode.id === modeId)) {
      return false;
    }

    if (tabId === "ideas") {
      ideasMode = modeId as typeof ideasMode;
      return true;
    }

    if (tabId === "equity_research") {
      equityResearchMode = modeId as EquityResearchMode;
      if (equityResearchMode === "overview" && !$researchOverview) {
        await loadResearchOverview();
      }
      if (equityResearchMode === "saved_equity_research") {
        await loadSavedResearch();
      }
      return true;
    }

    if (tabId === "strategy_lab") {
      strategyLabMode = modeId as StrategyLabMode;
      if (strategyLabMode === "saved_runs") {
        await loadSavedResearch();
      }
      return true;
    }

    if (tabId === "macro") {
      await loadMacroWorkspace({ mode: modeId as MacroContextState["mode"] });
      return true;
    }

    if (tabId === "crypto") {
      cryptoMode = modeId as CryptoMode;
      return true;
    }

    if (tabId === "fundamentals") {
      fundamentalsMode = modeId as FundamentalsMode;
      return true;
    }

    if (tabId === "commodities") {
      commoditiesMode = modeId as CommodityMode;
      await loadCommoditiesWorkspace({ mode: commoditiesMode });
      return true;
    }

    if (tabId === "maritime") {
      maritimeMode = modeId as MaritimeMode;
      await loadMaritimeWorkspace({ mode: maritimeMode });
      return true;
    }

    if (tabId === "prediction_markets") {
      predictionMarketsMode = modeId as PredictionMarketsMode;
      return true;
    }

    if (tabId === "iv") {
      optionsMode = modeId as OptionsMode;
      return true;
    }

    if (tabId === "risk") {
      riskMode = modeId as RiskMode;
      return true;
    }

    return false;
  }

  function getCurrentModeId(tabId: TabId) {
    if (tabId === "ideas") return ideasMode;
    if (tabId === "equity_research") return equityResearchMode;
    if (tabId === "strategy_lab") return strategyLabMode;
    if (tabId === "macro") return $macroContext.mode;
    if (tabId === "crypto") return cryptoMode;
    if (tabId === "fundamentals") return fundamentalsMode;
    if (tabId === "commodities") return commoditiesMode;
    if (tabId === "maritime") return maritimeMode;
    if (tabId === "prediction_markets") return predictionMarketsMode;
    if (tabId === "iv") return optionsMode;
    if (tabId === "risk") return riskMode;
    return null;
  }

  async function selectAdjacentTab(direction: -1 | 1) {
    if (!workspaceMode) {
      return false;
    }
    const tabs = getOrderedWorkspaceTabs(workspaceMode, $workspaceTabOrders);
    const currentIndex = tabs.findIndex((tab) => tab.id === $activeTab);
    if (currentIndex < 0 || tabs.length < 2) {
      return false;
    }
    const nextIndex = (currentIndex + direction + tabs.length) % tabs.length;
    await selectTab(tabs[nextIndex].id);
    return true;
  }

  async function selectAdjacentMode(direction: -1 | 1) {
    const modes = getTabModes($activeTab);
    if (modes.length < 2) {
      return false;
    }
    const currentModeId = getCurrentModeId($activeTab);
    const currentIndex = Math.max(0, modes.findIndex((mode) => mode.id === currentModeId));
    const nextIndex = (currentIndex + direction + modes.length) % modes.length;
    return selectModeById($activeTab, modes[nextIndex].id);
  }

  async function selectNavigationRoute(route: NavigationRouteMatch) {
    const routeTab = normalizeAppTabId(route.tab.id);
    if (!workspaceMode || !isWorkspaceTab(workspaceMode, routeTab)) {
      resetNavigationSearch();
      return;
    }
    await selectTab(routeTab);
    if (route.mode) {
      await selectModeById(routeTab, route.mode.id);
    }
  }

  async function openSitrepHandoff(handoff: SitrepHandoffRequest) {
    workspaceMode = "research";
    const targetTab = normalizeAppTabId(handoff.targetTab);
    if (handoff.symbol) {
      selectSharedEquity(handoff.symbol, handoff.label ?? null, "sitrep");
    }
    // P2 2026-10-21: la carga al abrir Commodities usa el instrumento pedido, no el WTI por defecto.
    if (targetTab === "commodities" && handoff.commodityId) {
      requestCommodityInstrument(handoff.commodityId);
    }

    await selectTab(targetTab);

    if (targetTab === "equity_research" && handoff.symbol) {
      // An explicit handoff overrides any preserved basket; passive tab returns do not.
      equityResearchMode = "scope_analysis";
      await ensureSingleEquityResearch(handoff.symbol, handoff.timeframe);
      if (handoff.targetMode) {
        await selectModeById(targetTab, handoff.targetMode);
      }
      return;
    }

    if (targetTab === "equity_research" && handoff.targetMode === "overview") {
      await loadResearchOverview({ timeframe: handoff.timeframe ?? undefined });
      await selectModeById(targetTab, "overview");
      return;
    }

    if (targetTab === "macro") {
      await loadMacroWorkspace({
        mode: (handoff.targetMode ?? "snapshot") as MacroContextState["mode"],
        region: handoff.region as MacroContextState["region"] | undefined,
        timeframe: handoff.timeframe as MacroContextState["timeframe"] | undefined,
        theme: handoff.theme as MacroContextState["theme"] | undefined
      });
      return;
    }

    if (targetTab === "commodities") {
      const nextMode = (handoff.targetMode ?? "overview") as CommodityMode;
      commoditiesMode = nextMode;
      await loadCommoditiesWorkspace({
        mode: nextMode,
        selectedInstrumentId: handoff.commodityId ?? undefined
      });
      return;
    }

    if (targetTab === "prediction_markets") {
      if (handoff.marketId) {
        await selectPredictionMarket(handoff.marketId);
      }
      return;
    }

    if (handoff.targetMode) {
      await selectModeById(targetTab, handoff.targetMode);
    }
  }

  /**
   * Abre Sealanes enfocado en la entidad de un handoff (GUA-20261021-7).
   *
   * Contrato de recepción para cualquier pestaña: un CrossTabHandoffEnvelope con
   * intended_target_tab "maritime". La vista resuelve el destino contra la
   * geografía estática; si no lo encuentra, lo dice en lugar de callar.
   */
  async function openMaritimeFocusHandoff(handoff: CrossTabHandoffEnvelope) {
    const request = maritimeFocusFromHandoff({ ...handoff, intended_target_tab: "maritime" });
    if (!request) return;
    workspaceMode = "research";
    maritimeFocusRequest = request;
    maritimeMode = request.lens;
    await selectTab("maritime");
  }

  /**
   * Open a Prediction Markets outward handoff in its target tab.
   *
   * The envelope carries the entity, the target mode, and the contract's own
   * event window; each is applied where the target tab can accept it, and any
   * part a target cannot honor is reported rather than dropped.
   */
  async function openPredictionCrossDomainHandoff(handoff: CrossTabHandoffEnvelope) {
    const targetTab = normalizeAppTabId(handoff.intended_target_tab as TabId);
    const ids = handoff.normalized_ids ?? {};
    const entityLabel = handoff.selected_entity?.label ?? targetTab;

    if (targetTab === "maritime") {
      await openMaritimeFocusHandoff(handoff);
    } else {
      await openSitrepHandoff({
        targetTab,
        targetMode: handoff.intended_target_mode ?? undefined,
        commodityId: ids.commodity_id ?? null,
        region: ids.region ?? null,
        theme: ids.theme ?? null,
        timeframe: ids.timeframe ?? null
      });
    }

    consoleEntries = [
      {
        label: "Handoff",
        message: `${entityLabel} opened in ${getTabLabel(targetTab)}${
          handoff.intended_target_mode ? ` / ${handoff.intended_target_mode}` : ""
        }.`,
        tone: "action" as const
      },
      ...handoff.warnings.map((warning) => ({
        label: "Handoff",
        message: warning,
        tone: "warning" as const
      })),
      ...consoleEntries
    ].slice(0, 12);
  }

  async function handleAppKeydown(event: KeyboardEvent) {
    // Con el asistente abierto (modal) los atajos globales no deben actuar detrás de él.
    if (event.defaultPrevented || setupOpen) {
      return;
    }

    const hasDismissibleSurface = sidebarOpen || copilotOpen || settingsOpen;
    const editableTarget = isEditableEventTarget(event.target);

    if (matchesActionKeybinding(event, "dismiss_surface")) {
      if (hasDismissibleSurface) {
        event.preventDefault();
        dismissSurfaces();
      }
      return;
    }

    if (matchesActionKeybinding(event, "refresh_view")) {
      event.preventDefault();
      await handleRefreshWorkspace();
      return;
    }

    if (matchesActionKeybinding(event, "open_settings")) {
      if (!editableTarget && workspaceMode != null) {
        event.preventDefault();
        settingsOpen = true;
        sidebarOpen = false;
        copilotOpen = false;
      }
      return;
    }

    if (editableTarget) {
      return;
    }

    if (matchesActionKeybinding(event, "toggle_sidebar")) {
      if (workspaceMode != null) {
        event.preventDefault();
        handleToggleSidebar();
      }
      return;
    }

    if (matchesActionKeybinding(event, "switch_portfolio_workspace")) {
      event.preventDefault();
      await switchWorkspace("portfolio");
      return;
    }

    if (matchesActionKeybinding(event, "switch_research_workspace")) {
      event.preventDefault();
      await switchWorkspace("research");
      return;
    }

    if (matchesActionKeybinding(event, "previous_tab")) {
      if (workspaceMode != null) {
        event.preventDefault();
        await selectAdjacentTab(-1);
      }
      return;
    }

    if (matchesActionKeybinding(event, "next_tab")) {
      if (workspaceMode != null) {
        event.preventDefault();
        await selectAdjacentTab(1);
      }
      return;
    }

    if (matchesActionKeybinding(event, "previous_mode")) {
      if (workspaceMode != null) {
        event.preventDefault();
        await selectAdjacentMode(-1);
      }
      return;
    }

    if (matchesActionKeybinding(event, "next_mode")) {
      if (workspaceMode != null) {
        event.preventDefault();
        await selectAdjacentMode(1);
      }
      return;
    }

    const numberShortcutIndex = getNumberShortcutIndex(event);

    if (
      workspaceMode != null &&
      event.shiftKey &&
      !event.ctrlKey &&
      !event.altKey &&
      !event.metaKey &&
      numberShortcutIndex != null
    ) {
      if (getModeByShortcutIndex($activeTab, numberShortcutIndex)) {
        event.preventDefault();
        await selectModeByShortcutIndex(numberShortcutIndex);
      }
      return;
    }

    if (
      workspaceMode != null &&
      event.ctrlKey &&
      !event.shiftKey &&
      !event.altKey &&
      !event.metaKey &&
      numberShortcutIndex != null
    ) {
      const nextTab = getTabByShortcutIndex(workspaceMode, $workspaceTabOrders, numberShortcutIndex);
      if (nextTab) {
        event.preventDefault();
        await selectTab(nextTab);
      }
    }
  }
</script>

{#if workspaceMode == null}
  <LandingPage
    status={$systemStatus}
    busy={$loading.status}
    onConnect={handleConnectionToggle}
    onEnterPortfolio={() => enterWorkspace("portfolio")}
    onEnterResearch={() => enterWorkspace("research")}
    onOpenSetup={handleOpenSetup}
    onOpenGuide={() => void handleOpenGuide("guide")}
  />
{:else}
  <Shell
    activeTab={$activeTab}
    workspaceMode={workspaceMode}
    workspaceTabOrders={$workspaceTabOrders}
    searchResetToken={navigationSearchResetToken}
    tabs={tabBarTabs}
    selectedEquity={$sharedEquitySelection}
    selectedPortfolio={$researchResult?.scope_type === "synthetic_portfolio"
      ? { variant: "research" }
      : $portfolioSnapshot
      ? { variant: "live" }
      : null}
    copilotOpen={copilotOpen}
    onSelectTab={selectTab}
    onSelectRoute={selectNavigationRoute}
    onClearSelectedEquity={clearSharedEquitySelection}
    onClearSelectedPortfolio={handleClearSelectedPortfolio}
    onToggleCopilot={handleToggleCopilot}
    onToggleSidebar={handleToggleSidebar}
  >
    <svelte:fragment slot="actions">
      {#if workspaceMode != null}
        <IdeaNotificationCenter
          notifications={$ideaNotifications}
          onOpenIdea={openIdea}
          onAcknowledge={acknowledgeIdeaCriterion}
          onRefresh={loadIdeaNotifications}
        />
      {/if}
    </svelte:fragment>
    <svelte:fragment slot="status">
      <StatusRail
        status={$systemStatus}
        providerUsage={$providerUsage}
        copilotDiagnostics={$copilotDiagnostics}
        requestMetrics={$requestMetrics}
        pollingState={{
          system: true,
          providerUsage: settingsOpen,
          iv: ivPollingActive
        }}
        workspaceMode={workspaceMode}
        busy={$loading.status || $loading.diagnostics || $loading.portfolio || $loading.researchOverview || $loading.macro || $loading.commodities || $loading.prediction || $loading.ivSession}
        settingsOpen={settingsOpen}
        onToggleConnection={handleConnectionToggle}
        onBaseCurrencyChange={handleBaseCurrencyChange}
        onMarketDataModeChange={handleMarketDataModeChange}
        onRefresh={handleRefreshWorkspace}
        onChangeView={handleChangeView}
        onToggleSettings={handleToggleSettings}
        onOpenKeyBindings={handleOpenKeyBindings}
        onOpenSetup={handleOpenSetup}
        onOpenGuide={(section) => void handleOpenGuide(section)}
        onReportProblem={handleOpenReportProblem}
      />
    </svelte:fragment>

    <section class="workspace-shell">
      <TabBar
        activeTab={$activeTab}
        open={sidebarOpen}
        tabs={tabBarTabs}
        onSelect={selectTab}
        onClose={() => sidebarOpen = false}
        onReset={handleResetTabOrder}
        onReorder={handleTabReorder}
      />

      <section class="workspace-main">
        <!-- La vista activa falla sola: TabBar, atajos y topbar siguen vivos; Retry o cambiar de pestaña la remonta (GUA-20261021-1). -->
        <ViewErrorBoundary resetKey={$activeTab}>
        {#if activeViewLoadError}
          <div class="view-load-state" role="alert">
            <strong>Unable to load view</strong>
            <span>{activeViewLoadError}</span>
          </div>
        {:else if activeViewComponent == null || activeViewTab !== $activeTab || activeViewLoading === $activeTab}
          <div class="view-load-state" aria-live="polite">
            <strong>Loading workspace</strong>
          </div>
        {:else if retainedWorkingEvidence && retainedWorkingEvidence.owning_tab === $activeTab}
          <RetainedWorkingEvidence analysis={retainedWorkingEvidence} onClose={() => { retainedWorkingEvidence = null; void selectTab($activeTab); }} />
        {:else if $activeTab === "portfolio"}
          <svelte:component
            this={activeViewComponent}
            snapshot={$portfolioSnapshot}
            history={$portfolioHistory}
            performance={$portfolioPerformance}
            loading={$loading.portfolio}
            systemStatus={$systemStatus}
            providerUsage={$providerUsage}
            diagnostics={$diagnostics}
            diagnosticsLog={$diagnosticsLog}
            consoleEntries={consoleEntries}
            diagnosticsOpen={diagnosticsOpen}
            diagnosticsLoading={$loading.diagnostics}
            diagnosticsActionLoading={$loading.diagnosticsAction || $loading.portfolioAction}
            onRefreshSnapshot={loadPortfolioSnapshot}
            onReloadPerformance={loadPortfolioPerformance}
            onToggleDiagnostics={handleToggleDiagnostics}
            onRefreshDiagnostics={loadDiagnostics}
            onRunDiagnostics={handleRunDiagnostics}
            onForceSubscribe={handleForceSubscribe}
            onClearHistory={handleClearHistory}
          />
        {:else if $activeTab === "sitrep"}
          <svelte:component
            this={activeViewComponent}
            system={$systemStatus}
            overview={$researchOverview}
            indicesOverview={$sitrepIndicesOverview}
            news={$newsFeed}
            macro={$macroSnapshot}
            commodities={$commoditiesWorkspace}
            prediction={$predictionMarketScreener}
            loading={$loading.researchOverview || $loading.news || $loading.macro || $loading.commodities || $loading.prediction}
            onLoadNews={loadNewsFeed}
            onLoadOverview={loadResearchOverview}
            onLoadIndicesOverview={loadSitrepIndicesOverview}
            onLoadMacro={loadMacroWorkspace}
            onLoadCommodities={loadCommoditiesWorkspace}
            onLoadPrediction={loadPredictionMarketScreener}
            onLoadWorkspace={loadSitrepWorkspace}
            selectedEquitySymbol={$sharedEquitySelection?.symbol ?? null}
            onSelectEquity={(symbol: string, label?: string | null) => selectSharedEquity(symbol, label, "sitrep")}
            onOpenHandoff={openSitrepHandoff}
            workspaceMeta={$sitrepWorkspaceMeta}
            followUps={$sitrepFollowUps}
            onLoadFollowUps={loadSitrepFollowUps}
            onToggleFollowUp={toggleSitrepFollowUpItem}
            onUpdateFollowUp={(id: string, patch: { note?: string; status?: "open" | "resolved" }) => updateSitrepFollowUpItem(id, patch)}
            onDismissFollowUp={dismissSitrepFollowUpItem}
            promotedFollowUps={promotedFollowUps}
            onPromoteFollowUp={promoteSitrepFollowUp}
            ideaNotifications={$ideaNotifications?.items ?? []}
            ideaNotificationLimitation={$ideaNotifications?.limitation ?? ""}
            onOpenIdea={openIdea}
            onAcknowledgeIdeaCriterion={acknowledgeIdeaCriterion}
          />
        {:else if $activeTab === "ideas"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={ideasMode}
            list={$ideaList}
            idea={$activeIdea}
            loading={$ideasLoading}
            errorMessage={$ideasError}
            onOpenIdea={openIdea}
            onCreateIdea={createIdea}
            onPatchIdea={patchIdea}
            onUnpinEvidence={unpinEvidence}
            onAddJournalEntry={addIdeaJournalEntry}
            onTransition={transitionIdea}
            onDeleteIdea={deleteIdea}
            onExportIdea={exportIdea}
            onReopen={openHandoffEnvelope}
            observables={$ideaObservables}
            criteriaBusy={$criteriaBusy}
            onLoadObservables={loadIdeaObservables}
            onSaveCriterion={saveIdeaCriterion}
            onRemoveCriterion={removeCriterion}
            onAcknowledgeCriterion={acknowledgeIdeaCriterion}
            onEvaluateIdea={(ideaId: string) => evaluateIdea(ideaId, "manual")}
            onPreviewObservable={previewObservable}
            onLoadEvents={() => loadMacroEventOptions("US")}
            tracking={$ideaTracking}
            trackingLoading={$ideaTrackingLoading}
            trackingError={$ideaTrackingError}
            onLoadTracking={loadIdeaTracking}
            onLoadIntraday={loadIdeaIntraday}
            onUpdateTracking={updateIdeaTracking}
            reviewStats={$ideaReviewStats}
            onLoadReview={loadIdeaReview}
            onCloseIdea={closeIdea}
            analysisBusy={$ideaAnalysisBusy}
            analysisError={$ideaAnalysisError}
            onRunTest={runIdeaTest}
            onRunRisk={runIdeaRisk}
            signalBusy={$ideaSignalBusy}
            signalError={$ideaSignalError}
            onAttachSignal={attachIdeaSignal}
            onDetachSignal={detachIdeaSignal}
          />
        {:else if $activeTab === "equity_research"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={equityResearchMode}
            workingAnalysis={researchWorkingAnalysis}
            onCloseWorkingAnalysis={() => { researchWorkingAnalysis = null; }}
            overview={$researchOverview}
            result={$researchResult}
            strategyResult={$strategyLabResult}
            compareResult={$researchCompareResult}
            savedItems={$savedResearchItems}
            loading={$loading.research}
            overviewLoading={$loading.researchOverview}
            compareLoading={$loading.compareScenario}
            savedLoading={$loading.savedResearch}
            riskHandoffLoading={riskHandoffRunning}
            selectedEquitySymbol={$sharedEquitySelection?.symbol ?? null}
            onLoadOverview={loadResearchOverview}
            onRun={runResearchFromView}
            onSelectEquity={(symbol: string, label?: string | null) => selectSharedEquity(symbol, label, $activeTab)}
            onCompare={compareResearch}
            onLoadSaved={loadSavedResearch}
            onSaveResearch={saveResearchItem}
            onDeleteSaved={deleteSavedResearchItem}
            onOpenRisk={openRiskFromResearch}
            onOpenIv={openIvFromResearch}
            onOpenStrategyLab={openStrategyLabFromEquityResearch}
            onSendToStrategyLab={handleStrategyLabHandoff}
          />
        {:else if $activeTab === "strategy_lab"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={strategyLabMode}
            result={$researchResult}
            strategyResult={$strategyLabResult}
            strategyComposition={$strategyLabComposition}
            compositionStaleMessage={$strategyLabCompositionStale ?? ""}
            workingAnalysis={strategyLabWorkingAnalysis}
            savedItems={$savedResearchItems}
            strategyLoading={$loading.strategyLab}
            savedLoading={$loading.savedResearch}
            riskHandoffLoading={riskHandoffRunning}
            onAnalyzeStrategy={analyzeStrategyLab}
            onComposeStrategy={composeStrategyLab}
            onComposePortfolioStrategy={composeStrategyLabPortfolio}
            onValidatePortfolioStrategy={validateStrategyLabPortfolio}
            onLoadSaved={loadSavedResearch}
            onSaveResearch={saveResearchItem}
            onDeleteSaved={deleteSavedResearchItem}
            onRestoreStrategy={restoreStrategyLabResult}
            onRestoreComposition={restoreStrategyLabComposition}
            errorMessage={$lastError}
            onOpenRisk={openRiskFromResearch}
            strategyLabHandoffs={$strategyLabHandoffQueue}
            handoffLoading={$loading.strategyLabHandoff}
            onResolveStrategyLabHandoffs={resolvePendingStrategyLabHandoffs}
            onDismissStrategyLabHandoff={dismissStrategyLabHandoff}
            onClearStrategyLabHandoffs={clearStrategyLabHandoffs}
            onAcceptStrategyLabHandoff={acceptResolvedStrategyLabHandoff}
            onReviveStrategyLabHandoff={reviveStrategyLabHandoff}
            onClearStaleStrategyLabHandoffs={clearStaleStrategyLabHandoffs}
          />
        {:else if $activeTab === "macro"}
          <svelte:component
            this={activeViewComponent}
            snapshot={$macroSnapshot}
            divergences={$macroDivergences}
            events={$macroEvents}
            histories={$macroSeriesHistories}
            loading={$loading.macro || $loading.macroHistory}
            onLoadWorkspace={loadMacroWorkspace}
            onLoadSeries={loadMacroSeriesHistory}
            onSendToStrategyLab={handleStrategyLabHandoff}
          />
        {:else if $activeTab === "commodities"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={commoditiesMode}
            workspace={$commoditiesWorkspace}
            loading={$loading.commodities}
            onLoadWorkspace={loadCommoditiesWorkspace}
            macroHistories={$macroSeriesHistories}
            onLoadMacroSeries={loadMacroSeriesHistory}
            onSendToStrategyLab={handleStrategyLabHandoff}
            onCrossDomainHandoff={openPredictionCrossDomainHandoff}
          />
        {:else if $activeTab === "prediction_markets"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={predictionMarketsMode}
            screener={$predictionMarketScreener}
            detail={$predictionMarketDetail}
            history={$predictionMarketHistory}
            outcomeSeries={$predictionMarketOutcomeSeries}
            comparison={$predictionMarketComparison}
            workingAnalysis={predictionWorkingAnalysis}
            onCloseWorkingAnalysis={() => { predictionWorkingAnalysis = null; }}
            wallet={$predictionMarketWallet}
            related={$predictionMarketRelated}
            eventBook={$predictionMarketEventBook}
            depth={$predictionMarketDepth}
            crossDomainHandoffs={$predictionMarketHandoffs}
            savedResearch={$predictionSavedResearch}
            compareSelection={$predictionCompareSelection}
            calibration={$predictionMarketCalibration}
            historyRange={$predictionHistoryRange}
            historyResolution={$predictionHistoryResolution}
            historyOutcomeId={$predictionHistoryOutcomeId}
            bind:calibrationLeadTimes={$predictionCalibrationLeadTimes}
            bind:calibrationSample={$predictionCalibrationSample}
            loading={$loading.prediction || $loading.predictionDetail}
            historyLoading={$loading.predictionHistory}
            compareLoading={$loading.predictionCompare}
            calibrationLoading={$loading.predictionCalibration}
            savedLoading={$loading.predictionSaved}
            onToggleWatchlist={togglePredictionWatchlistEntry}
            onSetCompareSelection={setPredictionCompareSelection}
            onSaveComparisonSet={savePredictionComparisonSet}
            onDeleteComparisonSet={deletePredictionComparisonSet}
            onLoadScreener={loadPredictionMarketScreener}
            onSelectMarket={selectPredictionMarket}
            onLoadHistory={loadPredictionMarketHistory}
            onCompare={runPredictionMarketComparison}
            onLoadEventBook={loadPredictionMarketEventBook}
            onLoadCalibration={loadPredictionMarketCalibration}
            onCrossDomainHandoff={openPredictionCrossDomainHandoff}
            onSendToStrategyLab={handleStrategyLabHandoff}
          />
        {:else if $activeTab === "crypto"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={cryptoMode}
            workspace={$cryptoWorkspace}
            detail={$cryptoTokenDetail}
            history={$cryptoPriceHistory}
            liquidity={$cryptoLiquidity}
            flow={$cryptoFlowSummary}
            comparison={$cryptoComparison}
            syntheticPortfolio={$cryptoSyntheticPortfolio}
            loading={$loading.crypto || $loading.cryptoDetail}
            portfolioLoading={$loading.cryptoPortfolio}
            onLoadWorkspace={loadCryptoWorkspace}
            onSelectToken={selectCryptoToken}
            onRunSyntheticPortfolio={runCryptoSyntheticPortfolio}
            onClearSyntheticPortfolio={clearCryptoSyntheticPortfolio}
          />
        {:else if $activeTab === "fundamentals"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={fundamentalsMode}
            search={$fundamentalsSearch}
            selectedTicker={$selectedFundamentalsTicker}
            focusedTicker={$sharedEquitySelection?.symbol ?? null}
            overview={$fundamentalsOverview}
            financials={$fundamentalsFinancials}
            dcfModel={$fundamentalsDcfModel}
            peers={$fundamentalsPeers}
            reverseValuation={$fundamentalsReverseValuation}
            workingAnalysis={fundamentalsWorkingAnalysis}
            reference={$fundamentalsReference}
            dcfSnapshots={$fundamentalsDcfSnapshots}
            loading={$loading.fundamentals}
            searchState={$fundamentalsSearchState}
            loadWarnings={$fundamentalsLoadWarnings}
            secIdentityMissing={secIdentityMissing}
            onOpenSecIdentitySetup={handleOpenSecIdentitySetup}
            saving={$loading.fundamentalsSave}
            onSearch={loadFundamentalsSearch}
            onSelectCompany={selectFundamentalsCompanyFromView}
            onSavePeerBasket={saveFundamentalsPeerBasket}
            onSaveDcfModel={saveFundamentalsDcfModel}
            onSaveDcfSnapshot={saveFundamentalsDcfSnapshot}
            onLoadDcfSnapshot={loadFundamentalsDcfSnapshot}
            onSendToCopilot={handleSendToCopilot}
            onSendToStrategyLab={handleStrategyLabHandoff}
            onOpenRelatedTab={handleFundamentalsRelatedTab}
          />
        {:else if $activeTab === "maritime"}
          <svelte:component
            this={activeViewComponent}
            bind:mode={maritimeMode}
            workspace={$maritimeWorkspace}
            loading={$loading.maritime}
            focusRequest={maritimeFocusRequest}
            onLoadWorkspace={loadMaritimeWorkspace}
          />
        {:else if $activeTab === "copilot"}
          <svelte:component
            this={activeViewComponent}
            synthesisSurface={synthesisCopilotSurface}
            sessions={$copilotSessions}
            activeSession={$activeCopilotSession}
            artifacts={$copilotArtifacts}
            activeArtifact={$activeCopilotArtifact}
            artifactSaveState={$copilotArtifactSaveState}
            storageStatus={$copilotStorageStatus}
            diagnostics={$copilotDiagnostics}
            researchPlan={$copilotResearchPlan}
            operatorPlan={$copilotOperatorPlan}
            operatorResult={$copilotOperatorResult}
            latestHandoff={latestCopilotHandoff}
            loading={$loading.copilot}
            activeRun={$copilotActiveRun}
            runningSessionIds={$copilotRunningSessionIds}
            lastSubmission={$copilotLastSubmission}
            creatingSession={$copilotSessionCreating}
            sessionCreateError={$copilotSessionCreateError}
            onCancelRun={cancelCopilotRun}
            onGenerate={handleGenerateCopilotWorkspace}
            onRetryTurn={retryCopilotTurn}
            onPlan={handlePlanCopilotWorkspace}
            onOperatorPlan={handleOperatorPlanCopilotWorkspace}
            onRunOperator={handleRunOperatorCopilotWorkspace}
            onArchiveSession={handleArchiveCopilotSession}
            onRestoreSession={handleRestoreCopilotSession}
            onRenameSession={handleRenameCopilotSession}
            onDeleteSession={handleDeleteCopilotSession}
            onNewSession={handleNewCopilotSession}
            onLoadSessions={handleLoadCopilotWorkspaceState}
            onSelectSession={handleSelectCopilotSession}
            onSearchSessions={handleLoadCopilotSessionsFiltered}
            onToggleScope={handleToggleSynthesisScope}
            onOpenSource={handleOpenCopilotSource}
            onOpenWorkingAnalysis={handleOpenCopilotWorkingAnalysis}
            onDiscardWorkingAnalysis={handleDiscardCopilotWorkingAnalysis}
            onConfirmMutation={handleConfirmCopilotMutation}
            onRejectMutation={handleRejectCopilotMutation}
            onSelectArtifact={selectCopilotArtifact}
            onCreateArtifact={createCopilotArtifact}
            onUpdateArtifact={updateCopilotArtifact}
            onDuplicateArtifact={duplicateCopilotArtifact}
            onDeleteArtifact={deleteCopilotArtifact}
            onExportArtifact={exportCopilotArtifact}
          />
        {:else if $activeTab === "risk"}
          <svelte:component
            this={activeViewComponent}
            mode={workspaceMode}
            bind:activeMode={riskMode}
            snapshot={$portfolioSnapshot}
            researchSnapshot={$researchResult?.snapshot ?? null}
            strategyLabResearchBook={$strategyLabResearchBook}
            result={$riskResult}
            workingAnalysis={riskWorkingAnalysis}
            loading={$loading.risk}
            onCompute={computeRisk}
            stressReplay={$riskStressReplay}
            stressReplayLoading={$loading.riskStress}
            onLoadStressReplay={loadRiskStressReplay}
          />
        {:else}
          <svelte:component
            this={activeViewComponent}
            bind:mode={optionsMode}
            status={$systemStatus}
            requestedSymbol={ivRequestedSymbol}
            result={$ivSurface}
            workingAnalysis={optionsWorkingAnalysis}
            session={$ivSession}
            underlyingHistory={$ivUnderlyingHistory}
            underlyingPricePoints={$researchResult?.primary_price_points ?? []}
            researchPrimarySymbol={$researchResult?.primary_symbol ?? null}
            portfolioPositions={$portfolioSnapshot?.positions ?? []}
            loading={$loading.iv}
            sessionLoading={$loading.ivSession}
            errorMessage={$ivError}
            onLoad={handleLoadIvSurface}
            onStopSession={stopIvSession}
            onSendToCopilot={handleSendToCopilot}
            onSendToStrategyLab={handleStrategyLabHandoff}
          />
        {/if}
        </ViewErrorBoundary>
      </section>
    </section>

    <CopilotResearchCard
      open={copilotOpen}
      available={copilotSurface.supported}
      contextLabel={copilotSurface.contextLabel}
      domainLabel={copilotSurface.domainLabel}
      guidance={copilotSurface.guidance}
      thread={copilotSurface.thread}
      loading={$loading.copilot}
      activeRun={$copilotActiveRun}
      onCancelRun={cancelCopilotRun}
      onConfirmMutation={handleConfirmCopilotMutation}
      onRejectMutation={handleRejectCopilotMutation}
      placeholder={copilotSurface.placeholder}
      scopeOptions={copilotSurface.scopeOptions}
      selectedScopeDomains={copilotSurface.selectedScopeDomains}
      selectionMessage={copilotSurface.selectionMessage}
      onGenerate={handleGenerateCopilot}
      onRunOperator={handleRunOperatorCopilot}
      onOpenWorkspace={handleOpenShelfInCopilot}
      onToggleScope={handleToggleSynthesisScope}
      onOpenSource={handleOpenCopilotSource}
      onClose={() => copilotOpen = false}
    />
  </Shell>
{/if}

{#if setupOpen}
  <SetupWizard
    report={$setupReport}
    status={$systemStatus}
    firstRun={setupFirstRun}
    initialStep={setupInitialStep}
    loading={$loading.setup}
    loadError={$setupError}
    connectionBusy={$loading.status}
    onClose={handleCloseSetup}
    onSkip={skipSetup}
    onFinish={handleSetupFinish}
    onTestConnection={handleSetupTestConnection}
    onRetry={() => void loadSetupReport()}
    onSaveKeys={saveSetupKeys}
  />
{/if}

{#if guideOpen}
  <GettingStartedDialog
    initialSection={guideSection}
    envFilePath={$setupReport?.config.env_file_path ?? null}
    onClose={() => (guideOpen = false)}
    onOpenSetup={() => {
      guideOpen = false;
      handleOpenSetup();
    }}
    onReportProblem={handleOpenReportProblem}
  />
{/if}

{#if reportOpen}
  <ReportProblemDialog client={reportClient} onClose={() => (reportOpen = false)} />
{/if}

<!-- Workstream 11: progreso y fallo de «Restart now»; por encima de Setup mientras el backend está parado. -->
<BackendRestartOverlay />

<style>
  .workspace-shell {
    display: grid;
    gap: var(--space-4);
  }

  .workspace-main {
    min-width: 0;
  }

  .view-load-state {
    display: grid;
    gap: var(--space-2);
    min-height: 12rem;
    align-content: center;
    padding: var(--space-6);
    background: var(--panel-bg);
    color: var(--text-2);
    border-radius: var(--panel-radius);
  }

  .view-load-state strong {
    color: var(--text-0);
    font-size: var(--text-base);
    font-weight: 600;
  }

  .view-load-state span {
    font-size: var(--text-sm);
  }
</style>
