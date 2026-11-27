import {
    getAnalyticsSummary,
    getAdministrativeRegions,
    getAnalysisMap,
    getCellDetail,
    getDrainageLayer,
    getHealth,
    getOverview,
    getRegionStatistics
} from "./core/api.js";
import { renderCellDetails } from "./components/cell-panel.js";
import { renderRegionDetails } from "./components/territory-panel.js";
import { renderIcons } from "./components/icons.js";
import { notifyError, notifyInfo } from "./components/notifications.js";
import {
    renderAnalysisCharts,
    renderOverviewRiskChart,
    renderOverviewTrend,
    renderRainfallCharts,
    renderSusceptibilityCharts,
    resizeAnalyticsCharts
} from "./charts/analytics-charts.js";
import {
    clearAdministrativeSelection,
    clearMapSelection,
    fitMapToData,
    initializeMap,
    renderAdministrativeFeatures,
    renderDrainageFeatures,
    renderAnalysisFeatures,
    resizeMaps,
    selectAdministrativeRegion,
    setAdministrativeLayerVisibility,
    setAnalysisLayerVisibility,
    setAnalysisMetric,
    setDrainageLayerVisibility,
    setMapBaseLayer,
    toggleFullscreen
} from "./map/map.js";

const pageNames = {
    overview: "Visão geral",
    "risk-map": "Mapa de risco",
    rainfall: "Precipitação",
    susceptibility: "Susceptibilidade",
    analysis: "Análise de risco",
    methodology: "Dados e metodologia"
};
const pageMapIds = {
    overview: "overview-map",
    "risk-map": "risk-map",
    rainfall: "rainfall-map",
    susceptibility: "susceptibility-map"
};

let overview = null;
let analytics = null;
let currentDate = null;
let activePage = "overview";
let mapData = null;
let mapDate = null;
let administrativeData = null;
let drainageData = null;
let selectedCellId = null;
let selectedRegion = null;
let refreshing = false;
const initializedMaps = new Set();
let criticalSort = { key: "risk", direction: "desc" };
const activeActivities = new Map();
let activitySequence = 0;
let activityHideTimer = null;
let activityVisibleAt = null;
let detailRequestSequence = 0;
let mapTileHideTimer = null;
let mapTileVisibleAt = null;
let detailLoadingTimer = null;
let detailLoadingStartedAt = null;

const byId = id => document.getElementById(id);
const riskLabels = { 1: "Baixo", 2: "Moderado", 3: "Alto", 4: "Muito alto" };

function setText(id, value) {
    const node = byId(id);
    if (node) node.textContent = value;
}

function beginActivity(message) {
    const activityId = ++activitySequence;
    const activity = byId("app-activity");
    if (activityHideTimer !== null) {
        window.clearTimeout(activityHideTimer);
        activityHideTimer = null;
    }
    activeActivities.set(activityId, message);
    setText("app-activity-title", message);
    if (activity && !activity.classList.contains("is-visible")) {
        activity.classList.add("is-visible");
        activity.setAttribute("aria-hidden", "false");
        activityVisibleAt = Date.now();
    }

    return () => {
        activeActivities.delete(activityId);
        const latestMessage = [...activeActivities.values()].at(-1);
        if (latestMessage) {
            setText("app-activity-title", latestMessage);
            return;
        }
        const minimumVisibleTime = 280;
        const visibleDuration = activityVisibleAt === null ? minimumVisibleTime : Date.now() - activityVisibleAt;
        const hide = () => {
            activityHideTimer = null;
            if (activeActivities.size) return;
            activity?.classList.remove("is-visible");
            activity?.setAttribute("aria-hidden", "true");
            activityVisibleAt = null;
        };
        if (visibleDuration < minimumVisibleTime) {
            activityHideTimer = window.setTimeout(hide, minimumVisibleTime - visibleDuration);
        } else {
            hide();
        }
    };
}

function setDetailLoading(visible, title = "A consultar dados", description = "A pesquisar informação territorial...") {
    const panel = byId("detail-panel");
    const loading = byId("detail-loading");
    if (detailLoadingTimer !== null) {
        window.clearTimeout(detailLoadingTimer);
        detailLoadingTimer = null;
    }
    loading?.classList.toggle("hidden", !visible);
    if (panel) panel.setAttribute("aria-busy", String(visible));
    if (visible) detailLoadingStartedAt = Date.now();
    else detailLoadingStartedAt = null;
    setText("detail-loading-title", title);
    setText("detail-loading-description", description);
}

function finishDetailLoading(requestId) {
    const minimumVisibleTime = 260;
    const elapsed = detailLoadingStartedAt === null ? minimumVisibleTime : Date.now() - detailLoadingStartedAt;
    const hide = () => {
        detailLoadingTimer = null;
        if (requestId === detailRequestSequence) setDetailLoading(false);
    };
    if (elapsed < minimumVisibleTime) {
        detailLoadingTimer = window.setTimeout(hide, minimumVisibleTime - elapsed);
    } else {
        hide();
    }
}

function setMapTileLoading(loading) {
    const indicator = byId("map-tile-loading");
    if (!indicator) return;
    if (mapTileHideTimer !== null) {
        window.clearTimeout(mapTileHideTimer);
        mapTileHideTimer = null;
    }
    if (loading) {
        mapTileVisibleAt = Date.now();
        indicator.classList.remove("hidden");
    } else {
        const minimumVisibleTime = 240;
        const elapsed = mapTileVisibleAt === null ? minimumVisibleTime : Date.now() - mapTileVisibleAt;
        const hide = () => {
            mapTileHideTimer = null;
            indicator.classList.add("hidden");
            mapTileVisibleAt = null;
        };
        if (elapsed < minimumVisibleTime) {
            mapTileHideTimer = window.setTimeout(hide, minimumVisibleTime - elapsed);
        } else {
            hide();
        }
    }
}

function number(value, digits = 2) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    return Number(value).toLocaleString("pt-PT", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
    });
}

function dateLabel(value) {
    if (!value) return "—";
    const date = new Date(`${value}T12:00:00`);
    return Number.isNaN(date.getTime())
        ? value
        : date.toLocaleDateString("pt-PT", { day: "2-digit", month: "short", year: "numeric" });
}

function currentForecast() {
    return analytics?.forecast_daily.find(item => item.date === currentDate) || null;
}

function currentRiskSummary() {
    return analytics?.risk_daily.find(item => item.date === currentDate) || null;
}

function updateHealth(healthy, message) {
    const indicator = byId("system-status-indicator");
    setText("system-status-text", message);
    if (indicator) {
        indicator.classList.toggle("online", healthy);
        indicator.classList.toggle("offline", !healthy);
    }
}

function updateDatePicker() {
    const selector = byId("risk-date");
    if (!selector || !analytics) return;
    const dates = analytics.forecast_daily.map(item => item.date);
    selector.replaceChildren();
    for (const date of dates) {
        selector.add(new Option(dateLabel(date), date));
    }
    if (!dates.includes(currentDate)) {
        currentDate = overview?.latest_risk_date && dates.includes(overview.latest_risk_date)
            ? overview.latest_risk_date
            : dates.at(-1) || null;
    }
    selector.value = currentDate || "";
    selector.disabled = dates.length === 0;
}

function updateHeader() {
    setText("breadcrumb-page", pageNames[activePage] || pageNames.overview);
    setText("last-update", overview?.last_calculation_at
        ? new Date(overview.last_calculation_at).toLocaleString("pt-PT")
        : "Não disponível");
}

function updateOverviewPage() {
    const stats = analytics?.susceptibility;
    const risk = currentRiskSummary();
    setText("ov-total-cells", number(overview?.total_cells, 0));
    setText("ov-coverage", number(stats?.coverage_pct));
    setText("ov-susceptibility-count", `${number(stats?.available_cells, 0)} células disponíveis`);
    setText("ov-risk-cells", number(risk?.cells, 0));
    setText("ov-risk-date", dateLabel(currentDate));
    setText("ov-max-risk", number(risk?.maximum_risk, 3));
    const highestRiskFeature = (mapData?.features || []).find(feature =>
        feature.properties?.risk === risk?.maximum_risk
    );
    setText("ov-max-risk-level", highestRiskFeature?.properties?.risk_level == null
        ? "Sem dados"
        : riskLabels[highestRiskFeature.properties.risk_level] || "Desconhecido");
    setText("overview-period", analytics?.forecast_daily.length
        ? `${dateLabel(analytics.forecast_daily[0].date)} – ${dateLabel(analytics.forecast_daily.at(-1).date)}`
        : "Sem datas disponíveis");
    setText("ov-covered-cells", number(stats?.available_cells, 0));
    setText("ov-missing-cells", number(stats?.missing_cells, 0));
    const bar = byId("ov-coverage-bar");
    if (bar) bar.style.width = `${Math.max(0, Math.min(100, Number(stats?.coverage_pct) || 0))}%`;
    if (mapData) {
        renderOverviewRiskChart(mapData.features);
        renderOverviewTrend(mergeDailySeries());
    }
}

function mergeDailySeries() {
    const risks = new Map((analytics?.risk_daily || []).map(item => [item.date, item]));
    return (analytics?.forecast_daily || []).map(item => ({
        ...item,
        ...(risks.get(item.date) || {})
    }));
}

function updateMapPage() {
    if (!mapData) return;
    const features = mapData.features;
    const assessed = features.filter(feature => feature.properties?.risk !== null && feature.properties?.risk !== undefined);
    setText("total-cells", number(overview?.total_cells, 0));
    setText("coverage-value", number(overview?.susceptibility_coverage_pct));
    setText("coverage-description", `${number(overview?.cells_with_susceptibility, 0)} de ${number(overview?.total_cells, 0)} células`);
    setText("evaluated-cells", number(assessed.length, 0));
    setText("map-feature-count", `${number(assessed.length, 0)} avaliadas · ${number(features.length, 0)} células na grelha`);
    setText("map-coverage-note", `${number(assessed.length, 0)} células avaliadas; restantes sem classificação de risco`);
    setText("maximum-risk", number(currentRiskSummary()?.maximum_risk, 3));
}

function activeRiskMetric() {
    if (!byId("layer-risk")?.checked &&
        !byId("layer-susceptibility")?.checked &&
        !byId("layer-rainfall")?.checked) return null;
    if (byId("layer-susceptibility")?.checked) return "susceptibility";
    if (byId("layer-rainfall")?.checked) return "rainfall";
    return "risk";
}

function updateRiskMapLegend(metric) {
    const riskLegend = byId("map-risk-legend");
    const susceptibilityLegend = byId("map-susceptibility-legend");
    const rainfallLegend = byId("map-rainfall-legend");
    riskLegend?.classList.toggle("hidden", metric !== "risk");
    susceptibilityLegend?.classList.toggle("hidden", metric !== "susceptibility");
    rainfallLegend?.classList.toggle("hidden", metric !== "rainfall");
    const labels = {
        risk: "ÍNDICE DE RISCO",
        susceptibility: "SUSCEPTIBILIDADE",
        rainfall: "PRECIPITAÇÃO PREVISTA (MM)"
    };
    const label = metric ? labels[metric] : "CAMADA ANALÍTICA DESACTIVADA";
    setText("map-legend-title", label);
    setText("map-active-layer-label", `Camada analítica: ${label}`);

    if (metric === "rainfall") {
        const values = (mapData?.features || [])
            .map(feature => feature.properties?.rainfall_mm)
            .filter(value => value !== null && value !== undefined && Number.isFinite(Number(value)))
            .map(Number);
        setText("map-rainfall-min", values.length ? `${number(Math.min(...values))} mm` : "Sem dados");
        setText("map-rainfall-max", values.length ? `${number(Math.max(...values))} mm` : "Sem dados");
    }
    const progress = byId("coverage-progress");
    if (progress) progress.style.width = `${Math.max(0, Math.min(100, overview?.susceptibility_coverage_pct || 0))}%`;
}

function updateRainfallPage() {
    const stats = currentForecast();
    const first = analytics?.forecast_daily[0];
    const last = analytics?.forecast_daily.at(-1);
    setText("rain-selected-date", dateLabel(currentDate));
    setText("rain-average", stats ? `${number(stats.average_rainfall_mm)} mm` : "—");
    setText("rain-maximum", stats ? `${number(stats.maximum_rainfall_mm)} mm` : "—");
    setText("rain-hourly-maximum", stats ? `${number(stats.maximum_hourly_rainfall_mm)} mm` : "—");
    setText("rain-cells", number(stats?.cells, 0));
    setText("rain-period", first && last ? `${dateLabel(first.date)} – ${dateLabel(last.date)}` : "Sem dados");
    const threshold = analytics?.rainfall_thresholds.find(item => item.hours === 24);
    setText("rain-threshold-period", threshold
        ? `${dateLabel(threshold.start_date)} – ${dateLabel(threshold.end_date)}`
        : "Não disponível");
    renderRainfallCharts(
        analytics?.forecast_daily || [],
        currentDate,
        analytics?.rainfall_thresholds || []
    );
    setText("rain-map-count", `${number(mapData?.metadata?.returned_features, 0)} células`);
    updateRainfallMapLegend();
}

function updateRainfallMapLegend() {
    const metric = byId("rain-map-metric")?.value || "rainfall";
    const field = metric === "rainfall" ? "rainfall_mm" : `${metric}_mm`;
    const values = (mapData?.features || [])
        .map(feature => feature.properties?.[field])
        .filter(value => value !== null && value !== undefined && Number.isFinite(Number(value)))
        .map(Number);
    setText("rain-map-legend-title", metric.includes("antecedent")
        ? `Precipitação antecedente · ${metric.match(/\d+/)?.[0]} dias (mm)`
        : "Precipitação diária prevista (mm)");
    setText("rain-map-min", values.length ? "0 mm" : "Sem dados");
    setText("rain-map-max", values.length ? `${number(Math.max(...values))} mm` : "Sem dados");
}

function updateSusceptibilityPage() {
    const stats = analytics?.susceptibility;
    setText("sus-available", number(stats?.available_cells, 0));
    setText("sus-coverage", number(stats?.coverage_pct));
    setText("sus-missing", `${number(stats?.missing_cells, 0)} sem dados`);
    setText("sus-average", number(stats?.average_value, 3));
    setText("sus-range", stats?.minimum_value === null || stats?.maximum_value === null
        ? "—"
        : `${number(stats.minimum_value, 2)} – ${number(stats.maximum_value, 2)}`);
    setText("sus-coverage-label", `${number(stats?.coverage_pct)}%`);
    setText("sus-map-count", `${number(stats?.available_cells, 0)} células com índice · ${number(stats?.missing_cells, 0)} sem dados`);
    renderSusceptibilityCharts(stats || { classes: [] }, mapData?.features || []);
    updateSusceptibilityMapLegend();
}

function updateSusceptibilityMapLegend() {
    const metric = byId("sus-map-metric")?.value || "susceptibility";
    const labels = {
        susceptibility: "Susceptibilidade (0 — 1)",
        twi: "Índice TWI",
        slope: "Declive (graus)",
        elevation: "Elevação relativa (m)",
        flow: "Acumulação de fluxo"
    };
    setText("sus-map-legend-title", labels[metric] || "Camada temática");
    const isSusceptibility = metric === "susceptibility";
    byId("sus-map-gradient")?.classList.toggle("hidden", isSusceptibility);
    byId("sus-map-scale-values")?.classList.toggle("hidden", isSusceptibility);
    byId("sus-map-classes")?.classList.toggle("hidden", !isSusceptibility);
    byId("sus-map-class-labels")?.classList.toggle("hidden", !isSusceptibility);
    if (isSusceptibility) return;

    const fields = {
        twi: "twi",
        slope: "slope_deg",
        elevation: "relative_elevation_m",
        flow: "flow_accumulation"
    };
    const values = (mapData?.features || [])
        .map(feature => feature.properties?.[fields[metric]])
        .filter(value => value !== null && value !== undefined && Number.isFinite(Number(value)))
        .map(Number);
    setText("sus-map-min", values.length
        ? `${number(metric === "elevation" ? Math.min(...values) : 0)}${metric === "slope" ? "°" : ""}`
        : "Sem dados");
    setText("sus-map-max", values.length
        ? `${number(Math.max(...values))}${metric === "slope" ? "°" : ""}`
        : "Sem dados");
    const gradient = byId("sus-map-gradient");
    gradient?.classList.toggle("map-gradient--warm", metric === "slope");
    gradient?.classList.toggle("map-gradient--reverse", metric === "elevation");
    gradient?.classList.toggle("map-gradient--blue", !["slope", "elevation"].includes(metric));
}

function updateAnalysisPage() {
    const risk = currentRiskSummary();
    const features = mapData?.features || [];
    setText("analysis-date", dateLabel(currentDate));
    setText("analysis-average-risk", number(risk?.average_risk, 3));
    setText("analysis-maximum-risk", number(risk?.maximum_risk, 3));
    setText("analysis-average-danger", number(risk?.average_danger, 3));
    setText("analysis-average-sus", number(risk?.average_susceptibility, 3));
    renderAnalysisCharts(analytics?.risk_daily || [], features);
    renderCriticalCells(features);
}

function renderCriticalCells(features) {
    const body = byId("critical-cells-body");
    if (!body) return;
    const search = (byId("analysis-cell-filter")?.value || "").trim().toLocaleLowerCase();
    const rows = features
        .filter(feature => feature.properties?.risk !== null && feature.properties?.risk !== undefined)
        .filter(feature => !search ||
            String(feature.properties.cell_code || "").toLocaleLowerCase().includes(search) ||
            String(feature.properties.cell_id).includes(search))
        .sort((a, b) => {
            const first = a.properties[criticalSort.key];
            const second = b.properties[criticalSort.key];
            const comparison = typeof first === "string"
                ? String(first).localeCompare(String(second))
                : (Number(first) || 0) - (Number(second) || 0);
            return criticalSort.direction === "desc" ? -comparison : comparison;
        })
        .slice(0, 100);
    body.replaceChildren();
    if (!rows.length) {
        const row = body.insertRow();
        const cell = row.insertCell();
        cell.colSpan = 7;
        cell.textContent = "Não existem células com risco para os filtros seleccionados.";
        return;
    }
    for (const [index, feature] of rows.entries()) {
        const properties = feature.properties;
        const row = body.insertRow();
        row.tabIndex = 0;
        row.setAttribute("role", "button");
        row.setAttribute("aria-label", `Abrir detalhes da célula ${properties.cell_code}`);
        const values = [
            String(index + 1),
            dateLabel(currentDate),
            properties.cell_code || `Célula ${properties.cell_id}`,
            number(properties.danger, 3),
            number(properties.susceptibility, 3),
            number(properties.risk, 3),
            properties.risk_level === null ? "Sem dados" : (riskLabels[properties.risk_level] || "Desconhecido")
        ];
        for (const value of values) row.insertCell().textContent = value;
        row.addEventListener("click", () => openCellOnMap(properties));
        row.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                openCellOnMap(properties);
            }
        });
    }
}

function updateMethodologyPage() {
    setText("method-total-cells", number(overview?.total_cells, 0));
    setText("method-sus-cells", `${number(analytics?.susceptibility.available_cells, 0)} / ${number(overview?.total_cells, 0)}`);
    setText("method-forecast-cells", number(overview?.forecast_cells, 0));
    setText("method-risk-records", number(overview?.total_risk_records, 0));
    setText("method-forecast-period", analytics?.forecast_daily.length
        ? `${dateLabel(analytics.forecast_daily[0].date)} – ${dateLabel(analytics.forecast_daily.at(-1).date)}`
        : "Sem dados");
    const body = byId("thresholds-body");
    if (!body) return;
    body.replaceChildren();
    for (const threshold of analytics?.rainfall_thresholds || []) {
        const row = body.insertRow();
        [
            `${threshold.hours} h`,
            `${number(threshold.p90_mm)} mm`,
            `${number(threshold.p95_mm)} mm`,
            `${number(threshold.p99_mm)} mm`,
            `${dateLabel(threshold.start_date)} – ${dateLabel(threshold.end_date)}`
        ].forEach(value => row.insertCell().textContent = value);
    }
    if (!body.rows.length) {
        const row = body.insertRow();
        const cell = row.insertCell();
        cell.colSpan = 5;
        cell.textContent = "Sem limiares históricos disponíveis.";
    }
}

function renderMapForPage(page) {
    const mapId = pageMapIds[page];
    if (!mapId || !mapData) return;
    const mouseMove = page === "risk-map"
        ? latlng => setText("map-coordinates", `${latlng.lat.toFixed(5)}, ${latlng.lng.toFixed(5)}`)
        : null;
    if (!initializedMaps.has(mapId)) {
        initializeMap(
            mapId,
            properties => activePage === "risk-map"
                ? selectCell(properties)
                : openCellOnMap(properties),
            mouseMove,
            properties => selectRegion(properties),
            mapId === "risk-map" ? setMapTileLoading : null
        );
        initializedMaps.add(mapId);
    }
    if (page === "overview") {
        renderAdministrativeFeatures(mapId, administrativeData);
    }
    if (page === "risk-map") {
        renderAdministrativeFeatures(mapId, administrativeData);
        renderDrainageFeatures(mapId, drainageData);
        setAnalysisLayerVisibility(
            mapId,
            Boolean(byId("layer-risk")?.checked ||
                byId("layer-susceptibility")?.checked ||
                byId("layer-rainfall")?.checked)
        );
        setDrainageLayerVisibility(mapId, Boolean(byId("layer-drainage")?.checked));
    }
    const metric = page === "rainfall"
        ? (byId("rain-map-metric")?.value || "rainfall")
        : page === "susceptibility"
            ? (byId("sus-map-metric")?.value || "susceptibility")
            : page === "risk-map"
                ? (activeRiskMetric() || "risk")
                : "risk";
    const filters = page === "risk-map"
        ? {
            riskLevel: byId("risk-level-filter")?.value || "",
            search: byId("cell-search")?.value || ""
        }
        : {};
    renderAnalysisFeatures(mapId, mapData.features, metric, filters);
    if (page === "risk-map") updateRiskMapLegend(activeRiskMetric());
    if (page === "risk-map") byId("map-loading")?.classList.add("hidden");
}

async function ensureMapData() {
    if (mapData && mapDate === currentDate) return mapData;
    const response = await getAnalysisMap(currentDate);
    mapData = response;
    mapDate = currentDate;
    return response;
}

async function ensureAdministrativeData() {
    if (administrativeData) return administrativeData;
    administrativeData = await getAdministrativeRegions();
    const options = byId("territory-search-options");
    if (options) {
        options.replaceChildren();
        for (const feature of administrativeData.features || []) {
            const name = feature.properties?.name;
            if (!name) continue;
            const option = document.createElement("option");
            option.value = name;
            options.append(option);
        }
    }
    return administrativeData;
}

async function ensureDrainageData() {
    if (drainageData) return drainageData;
    drainageData = await getDrainageLayer();
    renderDrainageFeatures("risk-map", drainageData);
    return drainageData;
}

async function renderPage(page = activePage) {
    if (!analytics || !overview) return;
    if (["overview", "risk-map", "rainfall", "susceptibility", "analysis"].includes(page)) {
        if (page === "risk-map") byId("map-loading")?.classList.remove("hidden");
        try {
            const pending = [ensureMapData()];
            if (page === "overview" || page === "risk-map") pending.push(ensureAdministrativeData());
            await Promise.all(pending);
        } finally {
            if (page === "risk-map") byId("map-loading")?.classList.add("hidden");
        }
    }
    if (page === "overview") {
        updateOverviewPage();
        renderMapForPage(page);
    } else if (page === "risk-map") {
        updateMapPage();
        renderMapForPage(page);
    } else if (page === "rainfall") {
        updateRainfallPage();
        renderMapForPage(page);
    } else if (page === "susceptibility") {
        updateSusceptibilityPage();
        renderMapForPage(page);
    } else if (page === "analysis") {
        updateAnalysisPage();
    } else if (page === "methodology") {
        updateMethodologyPage();
    }
    renderIcons();
    window.setTimeout(() => {
        resizeMaps();
        resizeAnalyticsCharts();
    }, 120);
}

function setActivePage(page, updateHash = true) {
    if (!pageNames[page]) page = "overview";
    activePage = page;
    for (const section of document.querySelectorAll(".page-view")) {
        section.classList.toggle("hidden", section.id !== `page-${page}`);
        section.classList.remove("page-view--entering");
    }
    const activeSection = byId(`page-${page}`);
    if (activeSection) {
        void activeSection.offsetWidth;
        activeSection.classList.add("page-view--entering");
    }
    for (const link of document.querySelectorAll(".navigation-item[data-page]")) {
        const selected = link.dataset.page === page;
        link.classList.toggle("active", selected);
        if (selected) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
    }
    updateHeader();
    if (updateHash && window.location.hash !== `#${page}`) {
        window.history.replaceState(null, "", `#${page}`);
    }
    const finishActivity = beginActivity(`A preparar ${pageNames[page].toLocaleLowerCase()}...`);
    void renderPage(page).catch(handleError).finally(finishActivity);
}

async function selectCell(properties) {
    if (properties?.cell_id === null || properties?.cell_id === undefined) return;
    const requestId = ++detailRequestSequence;
    const finishActivity = beginActivity("A consultar a célula...");
    const requestedDate = currentDate;
    selectedCellId = properties.cell_id;
    selectedRegion = null;
    clearAdministrativeSelection("risk-map");
    byId("empty-selection")?.classList.add("hidden");
    byId("region-information")?.classList.add("hidden");
    byId("cell-information")?.classList.remove("hidden");
    setText("detail-panel-subtitle", "Detalhes da célula seleccionada");
    setDetailLoading(true, "A consultar a célula", "A cruzar coordenadas, território e indicadores...");
    try {
        const detail = await getCellDetail(selectedCellId);
        if (requestId !== detailRequestSequence || currentDate !== requestedDate) return;
        renderCellDetails(detail, currentDate);
        const selected = (detail.daily_risk || []).find(item => item.date === currentDate);
        setText("cell-danger", number(selected?.danger, 3));
        setText("cell-rainfall", selected?.rainfall_mm == null ? "Sem dados" : `${number(selected.rainfall_mm)} mm`);
        setText("cell-hourly-rainfall", selected?.max_hourly_rainfall_mm == null ? "Sem dados" : `${number(selected.max_hourly_rainfall_mm)} mm`);
        const antecedent = selected
            ? [selected.antecedent_rainfall_3d_mm, selected.antecedent_rainfall_7d_mm, selected.antecedent_rainfall_14d_mm]
                .map(value => value == null ? "Sem dados" : `${number(value)} mm`)
                .join(" / ")
            : "Sem dados";
        setText("cell-antecedent-rainfall", antecedent);
    } catch (error) {
        if (requestId === detailRequestSequence) handleError(error);
    } finally {
        finishActivity();
        if (requestId === detailRequestSequence) finishDetailLoading(requestId);
    }
}

async function selectRegion(properties) {
    if (!properties?.region_id) return;
    const requestId = ++detailRequestSequence;
    const finishActivity = beginActivity("A pesquisar a região...");
    selectedRegion = properties;
    selectedCellId = null;
    byId("empty-selection")?.classList.add("hidden");
    byId("cell-information")?.classList.add("hidden");
    byId("region-information")?.classList.remove("hidden");
    setText("detail-panel-subtitle", "Estatísticas territoriais da API");
    renderRegionDetails(properties, null);
    const requestedDate = currentDate;
    setDetailLoading(true, "A analisar a região", "A consultar células e estatísticas para a data seleccionada...");
    try {
        const statistics = await getRegionStatistics(properties.region_id, requestedDate);
        if (requestId === detailRequestSequence &&
            selectedRegion?.region_id === properties.region_id &&
            currentDate === requestedDate) {
            renderRegionDetails(properties, statistics);
        }
    } catch (error) {
        if (requestId === detailRequestSequence) handleError(error);
    } finally {
        finishActivity();
        if (requestId === detailRequestSequence) finishDetailLoading(requestId);
    }
}

function clearSelection() {
    detailRequestSequence += 1;
    setDetailLoading(false);
    selectedCellId = null;
    selectedRegion = null;
    clearMapSelection("risk-map");
    byId("cell-information")?.classList.add("hidden");
    byId("region-information")?.classList.add("hidden");
    byId("empty-selection")?.classList.remove("hidden");
    setText("detail-panel-subtitle", "Seleccione uma região ou célula");
}

function openCellOnMap(properties) {
    setActivePage("risk-map");
    selectedCellId = properties.cell_id;
    window.setTimeout(() => {
        void selectCell(properties);
        fitMapToData("risk-map");
    }, 180);
}

async function refreshApplication(showMessage = false) {
    if (refreshing) return;
    refreshing = true;
    const finishActivity = beginActivity("A actualizar os dados da plataforma...");
    const button = byId("refresh-button");
    button?.classList.add("is-loading");
    if (button) button.disabled = true;
    try {
        const [health, dashboard, summary] = await Promise.all([
            getHealth({ refresh: true }),
            getOverview({ refresh: true }),
            getAnalyticsSummary({ refresh: true })
        ]);
        if (health.status !== "healthy") throw new Error("A API está acessível, mas a base de dados não está disponível.");
        overview = dashboard;
        analytics = summary;
        mapData = null;
        mapDate = null;
        updateDatePicker();
        updateHealth(true, "Sistema operacional");
        updateHeader();
        await renderPage(activePage);
        if (showMessage) notifyInfo("Dados actualizados com sucesso.");
    } catch (error) {
        updateHealth(false, "Sistema indisponível");
        handleError(error);
    } finally {
        refreshing = false;
        finishActivity();
        button?.classList.remove("is-loading");
        if (button) button.disabled = false;
    }
}

function handleError(error) {
    console.error("HidroLuanda:", error);
    notifyError(error?.message || "Não foi possível carregar os dados.");
}

function bindEvents() {
    document.querySelectorAll(".navigation-item[data-page]").forEach(link => {
        link.addEventListener("click", event => {
            event.preventDefault();
            setActivePage(link.dataset.page);
        });
    });
    document.querySelectorAll("[data-navigate]").forEach(button => {
        button.addEventListener("click", () => setActivePage(button.dataset.navigate));
    });
    window.addEventListener("hashchange", () => {
        setActivePage(window.location.hash.slice(1), false);
    });
    byId("risk-date")?.addEventListener("change", async event => {
        const selectedCell = selectedCellId;
        const selectedRegionProperties = selectedRegion;
        currentDate = event.target.value || null;
        mapData = null;
        mapDate = null;
        const finishActivity = beginActivity(`A carregar dados de ${dateLabel(currentDate)}...`);
        try {
            await renderPage(activePage);
            if (activePage === "risk-map" && selectedCell !== null) {
                await selectCell({ cell_id: selectedCell });
            }
            if (activePage === "risk-map" && selectedRegionProperties) {
                await selectRegion(selectedRegionProperties);
            }
        } catch (error) {
            handleError(error);
        } finally {
            finishActivity();
        }
    });
    byId("refresh-button")?.addEventListener("click", () => void refreshApplication(true));
    byId("fit-map-button")?.addEventListener("click", () => fitMapToData("risk-map"));
    byId("fullscreen-map-button")?.addEventListener("click", () => toggleFullscreen("risk-map"));
    byId("fullscreen-map-icon")?.addEventListener("click", () => toggleFullscreen("risk-map"));
    byId("risk-level-filter")?.addEventListener("change", () => renderMapForPage("risk-map"));
    byId("cell-search")?.addEventListener("input", () => renderMapForPage("risk-map"));
    byId("clear-map-filters")?.addEventListener("click", () => {
        byId("risk-level-filter").value = "";
        byId("cell-search").value = "";
        byId("territory-search").value = "";
        renderMapForPage("risk-map");
    });
    byId("clear-selection")?.addEventListener("click", clearSelection);
    byId("map-base-layer")?.addEventListener("change", event => {
        setMapBaseLayer("risk-map", event.target.value);
    });
    byId("territory-search")?.addEventListener("change", event => {
        const query = event.target.value.trim().toLocaleLowerCase();
        if (!query || !administrativeData) return;
        const matches = (administrativeData.features || []).filter(feature =>
            String(feature.properties?.name || "").toLocaleLowerCase().includes(query)
        );
        const exact = matches.filter(feature =>
            String(feature.properties?.name || "").toLocaleLowerCase() === query
        );
        const candidate = (exact.length ? exact : matches).sort((a, b) => {
            const order = { municipality: 0, urban_district: 1, administrative_subdivision: 2, province: 3 };
            return (order[a.properties?.division_type] ?? 4) -
                (order[b.properties?.division_type] ?? 4);
        })[0];
        if (candidate) {
            selectAdministrativeRegion("risk-map", candidate.properties.region_id);
        }
    });
    [
        ["layer-province", "province"],
        ["layer-municipality", "municipality"],
        ["layer-district", "urban_district"],
        ["layer-subdivision", "administrative_subdivision"]
    ].forEach(([id, type]) => {
        byId(id)?.addEventListener("change", event => {
            setAdministrativeLayerVisibility("risk-map", type, event.target.checked);
        });
    });
    const analysisToggles = [
        ["layer-risk", "risk"],
        ["layer-susceptibility", "susceptibility"],
        ["layer-rainfall", "rainfall"]
    ];
    analysisToggles.forEach(([id, metric]) => {
        byId(id)?.addEventListener("change", event => {
            if (event.target.checked) {
                analysisToggles.forEach(([otherId]) => {
                    if (otherId !== id && byId(otherId)) byId(otherId).checked = false;
                });
                setAnalysisMetric("risk-map", metric);
            }
            const visible = analysisToggles.some(([toggleId]) => byId(toggleId)?.checked);
            setAnalysisLayerVisibility("risk-map", visible);
            updateRiskMapLegend(activeRiskMetric());
        });
    });
    byId("layer-drainage")?.addEventListener("change", async event => {
        const finishActivity = event.target.checked
            ? beginActivity("A carregar a rede de drenagem...")
            : () => {};
        try {
            if (event.target.checked) await ensureDrainageData();
            setDrainageLayerVisibility("risk-map", event.target.checked);
        } catch (error) {
            event.target.checked = false;
            handleError(error);
        } finally {
            finishActivity();
        }
    });
    byId("rain-map-metric")?.addEventListener("change", () => {
        updateRainfallMapLegend();
        renderMapForPage("rainfall");
    });
    byId("sus-map-metric")?.addEventListener("change", () => {
        updateSusceptibilityMapLegend();
        renderMapForPage("susceptibility");
    });
    byId("analysis-cell-filter")?.addEventListener("input", () => {
        renderCriticalCells(mapData?.features || []);
    });
    document.querySelectorAll("[data-sort-field]").forEach(button => {
        button.addEventListener("click", () => {
            const key = button.dataset.sortField;
            criticalSort = {
                key,
                direction: criticalSort.key === key && criticalSort.direction === "desc"
                    ? "asc"
                    : "desc"
            };
            renderCriticalCells(mapData?.features || []);
        });
    });
    window.addEventListener("resize", () => {
        resizeMaps();
        resizeAnalyticsCharts();
    });
}

async function initializeApplication() {
    renderIcons();
    bindEvents();
    const requestedPage = window.location.hash.slice(1);
    activePage = pageNames[requestedPage] ? requestedPage : "overview";
    setActivePage(activePage, false);
    try {
        await refreshApplication(false);
    } catch (error) {
        handleError(error);
    }
}

document.addEventListener("DOMContentLoaded", initializeApplication, { once: true });
