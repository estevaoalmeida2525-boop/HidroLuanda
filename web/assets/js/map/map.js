import L from "leaflet";

const RISK_COLORS = {
    1: "#22a06b",
    2: "#e5a000",
    3: "#e66b32",
    4: "#d64550"
};
const NO_DATA = "#aeb8c5";
const maps = new Map();
const palette = {
    risk: ["#22a06b", "#e5a000", "#e66b32", "#d64550"],
    rainfall: ["#eff6ff", "#bfdbfe", "#60a5fa", "#2563eb", "#173f70"],
    susceptibility: ["#d9f0e2", "#8ccfa8", "#f6d677", "#e89555", "#be4050"],
    twi: ["#eff6ff", "#bfdbfe", "#60a5fa", "#2563eb", "#173f70"],
    slope: ["#d9f0e2", "#8ccfa8", "#f6d677", "#e89555", "#be4050"],
    elevation: ["#be4050", "#e89555", "#f6d677", "#8ccfa8", "#d9f0e2"],
    flow: ["#eff6ff", "#bfdbfe", "#60a5fa", "#2563eb", "#173f70"]
};
const metricLabels = {
    risk: "Risco relativo",
    rainfall: "Precipitação prevista",
    antecedent_rainfall_3d: "Precipitação antecedente (3 dias)",
    antecedent_rainfall_7d: "Precipitação antecedente (7 dias)",
    antecedent_rainfall_14d: "Precipitação antecedente (14 dias)",
    susceptibility: "Susceptibilidade",
    twi: "Índice TWI",
    slope: "Declive",
    elevation: "Elevação relativa",
    flow: "Acumulação de fluxo"
};
const baseLayers = {
    streets: {
        url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        options: {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
        }
    },
    topographic: {
        url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
        options: {
            maxZoom: 19,
            attribution: "Tiles &copy; Esri, HERE, Garmin, Intermap, increment P Corp., GEBCO, USGS, FAO, NPS, NRCAN, GeoBase, IGN, Kadaster NL, Ordnance Survey, Esri Japan, METI, Esri China (Hong Kong), (c) OpenStreetMap contributors, and the GIS User Community"
        }
    },
    satellite: {
        url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        options: {
            maxZoom: 19,
            attribution: "Tiles &copy; Esri, Maxar, Earthstar Geographics, and the GIS User Community"
        }
    }
};
const administrativeStyles = {
    province: { color: "#173f70", weight: 2.5, fillOpacity: 0.02, dashArray: "7 5" },
    municipality: { color: "#1675a9", weight: 1.8, fillOpacity: 0.025 },
    urban_district: { color: "#495f8c", weight: 1.4, fillOpacity: 0.015, dashArray: "4 3" },
    administrative_subdivision: { color: "#75849a", weight: 1.2, fillOpacity: 0.01, dashArray: "2 4" }
};

function getNumericValue(properties, metric) {
    const fields = {
        risk: "risk",
        rainfall: "rainfall_mm",
        antecedent_rainfall_3d: "antecedent_rainfall_3d_mm",
        antecedent_rainfall_7d: "antecedent_rainfall_7d_mm",
        antecedent_rainfall_14d: "antecedent_rainfall_14d_mm",
        susceptibility: "susceptibility",
        twi: "twi",
        slope: "slope_deg",
        elevation: "relative_elevation_m",
        flow: "flow_accumulation"
    };
    const value = properties?.[fields[metric] || "risk"];
    return value === null || value === undefined || !Number.isFinite(Number(value))
        ? null
        : Number(value);
}

function colorForValue(value, metric, values) {
    if (value === null) return NO_DATA;
    if (metric === "risk") return RISK_COLORS[values.risk_level] || NO_DATA;
    if (metric === "susceptibility") {
        const index = Math.min(3, Math.floor(value * 4));
        return palette.susceptibility[index];
    }
    if (metric === "elevation") {
        const minimum = values.minimum;
        const maximum = values.maximum;
        const ratio = maximum === minimum ? 0.5 : (value - minimum) / (maximum - minimum);
        return palette.elevation[Math.min(4, Math.floor(ratio * 5))];
    }
    const maximum = values.maximum || 1;
    const ratio = Math.max(0, Math.min(0.999, value / maximum));
    const colors = palette[metric] || palette.rainfall;
    return colors[Math.min(4, Math.floor(ratio * 5))];
}

function styleFeature(feature, metric, values) {
    const properties = feature?.properties || {};
    const value = getNumericValue(properties, metric);
    const search = values.filters.search.trim().toLocaleLowerCase();
    const matchesSearch = !search ||
        String(properties.cell_code || "").toLocaleLowerCase().includes(search) ||
        String(properties.cell_id || "").includes(search);
    const matchesRisk = !values.filters.riskLevel ||
        String(properties.risk_level) === values.filters.riskLevel;
    const visible = matchesSearch && matchesRisk && values.visible;
    return {
        color: "#ffffff",
        weight: 0.7,
        opacity: visible ? 0.9 : 0,
        fillColor: colorForValue(value, metric, {
            risk_level: properties.risk_level,
            minimum: values.minimum,
            maximum: values.maximum
        }),
        fillOpacity: visible ? (value === null ? 0.42 : 0.78) : 0
    };
}

function tooltipValue(properties, metric) {
    const value = getNumericValue(properties, metric);
    if (value === null) return "Sem dados";
    if (metric.includes("rainfall")) return `${value.toLocaleString("pt-PT", { maximumFractionDigits: 2 })} mm`;
    if (metric === "slope") return `${value.toLocaleString("pt-PT", { maximumFractionDigits: 2 })}°`;
    if (metric === "flow") return value.toLocaleString("pt-PT", { maximumFractionDigits: 0 });
    return value.toLocaleString("pt-PT", { maximumFractionDigits: 3 });
}

function createTooltip(properties, metric) {
    const container = document.createElement("div");
    container.className = "map-cell-tooltip";
    const title = document.createElement("strong");
    title.textContent = properties.cell_code || `Célula ${properties.cell_id}`;
    const value = document.createElement("span");
    value.textContent = `${metricLabels[metric] || "Valor"}: ${tooltipValue(properties, metric)}`;
    container.append(title, value);
    if (properties.risk_label) {
        const level = document.createElement("span");
        level.textContent = `Classificação: ${properties.risk_label}`;
        container.append(level);
    }
    return container;
}

function restoreSelectedLayers(state) {
    if (state.selectedCellLayer && state.previousCellStyle) {
        state.selectedCellLayer.setStyle(state.previousCellStyle);
    }
    if (state.selectedRegionLayer) {
        state.selectedRegionLayer.setStyle(state.selectedRegionStyle);
    }
    state.selectedCellLayer = null;
    state.previousCellStyle = null;
    state.selectedRegionLayer = null;
    state.selectedRegionStyle = null;
}

function updateAdministrativeLabels(state) {
    const zoom = state.map.getZoom();
    state.regionLayers.forEach(({ feature, layer }) => {
        const type = feature.properties?.division_type;
        const visible = type === "province"
            ? zoom <= 7
            : type === "municipality"
                ? zoom >= 8 && zoom <= 10
                : type === "urban_district"
                    ? zoom >= 11 && zoom <= 13
                    : zoom >= 13;
        const element = layer.getTooltip()?.getElement();
        element?.classList.toggle("admin-region-label--hidden", !visible);
    });
}

function bindBasemapEvents(layer, state) {
    layer.on("loading", () => {
        if (state.baseLayer === layer) state.onBasemapLoading?.(true);
    });
    layer.on("load", () => {
        if (state.baseLayer === layer) state.onBasemapLoading?.(false);
    });
}

export function initializeMap(containerId, onCellSelect, onMouseMove, onRegionSelect, onBasemapLoading) {
    if (maps.has(containerId)) return maps.get(containerId).map;
    const map = L.map(containerId, { zoomControl: false, preferCanvas: true })
        .setView([-8.84, 13.23], 10);
    const baseLayer = L.tileLayer(baseLayers.streets.url, baseLayers.streets.options);
    const analysisLayer = L.featureGroup().addTo(map);
    const regionGroups = Object.fromEntries(
        Object.keys(administrativeStyles).map(type => [type, L.featureGroup()])
    );
    const drainageLayer = L.geoJSON(null, {
        style: { color: "#1479b8", weight: 2, opacity: 0.85 }
    });
    const state = {
        map,
        baseLayer,
        baseLayerName: "streets",
        analysisLayer,
        regionGroups,
        regionLayers: new Map(),
        drainageLayer,
        drainageLoaded: false,
        selectedCellLayer: null,
        previousCellStyle: null,
        selectedRegionLayer: null,
        selectedRegionStyle: null,
        features: [],
        metric: "risk",
        filters: { riskLevel: "", search: "" },
        analysisVisible: true,
        initialExtentSet: false,
        onCellSelect,
        onRegionSelect,
        onBasemapLoading
    };
    bindBasemapEvents(baseLayer, state);
    baseLayer.addTo(map);
    L.control.zoom({ position: "bottomright" }).addTo(map);
    L.control.scale({ imperial: false, position: "bottomleft" }).addTo(map);
    map.on("mousemove", event => onMouseMove?.(event.latlng));
    map.on("zoomend", () => updateAdministrativeLabels(state));
    maps.set(containerId, state);
    return map;
}

export function setMapBaseLayer(containerId, layerName) {
    const state = maps.get(containerId);
    const definition = baseLayers[layerName];
    if (!state || !definition || state.baseLayerName === layerName) return;
    state.map.removeLayer(state.baseLayer);
    state.baseLayer = L.tileLayer(definition.url, definition.options);
    state.baseLayerName = layerName;
    bindBasemapEvents(state.baseLayer, state);
    state.baseLayer.addTo(state.map);
}

export function renderAdministrativeFeatures(containerId, collection) {
    const state = maps.get(containerId);
    if (!state || !collection || state.regionLayers.size) return;

    for (const feature of collection.features || []) {
        const type = feature.properties?.division_type;
        const group = state.regionGroups[type];
        if (!group || !feature.geometry) continue;

        const style = administrativeStyles[type];
        const layer = L.geoJSON(feature, {
            style,
            onEachFeature: (item, polygon) => {
                polygon.bindTooltip(item.properties?.name || "Divisão administrativa", {
                    permanent: true,
                    direction: "center",
                    className: `admin-region-label admin-region-label--${type}`
                });
                polygon.on("click", () => {
                    if (state.selectedRegionLayer) {
                        state.selectedRegionLayer.setStyle(state.selectedRegionStyle);
                    }
                    if (state.selectedCellLayer && state.previousCellStyle) {
                        state.selectedCellLayer.setStyle(state.previousCellStyle);
                    }
                    state.selectedCellLayer = null;
                    state.previousCellStyle = null;
                    state.selectedRegionLayer = polygon;
                    state.selectedRegionStyle = { ...style };
                    polygon.setStyle({
                        color: "#c33e4b",
                        weight: 3,
                        fillColor: "#e55862",
                        fillOpacity: 0.16
                    });
                    polygon.bringToFront();
                    state.map.fitBounds(polygon.getBounds(), {
                        padding: [30, 30],
                        maxZoom: type === "province" ? 9 : 13
                    });
                    state.onRegionSelect?.(item.properties);
                });
            }
        });
        layer.addTo(group);
        state.regionLayers.set(feature.properties.region_id, {
            feature,
            layer: layer.getLayers()[0],
            group,
            style
        });
    }

    state.regionVisibility = {
        province: true,
        municipality: true,
        urban_district: true,
        administrative_subdivision: false,
        ...state.regionVisibility
    };
    Object.entries(state.regionVisibility).forEach(([type, visible]) => {
        const group = state.regionGroups[type];
        if (visible && !state.map.hasLayer(group)) group.addTo(state.map);
        if (!visible && state.map.hasLayer(group)) state.map.removeLayer(group);
    });
    updateAdministrativeLabels(state);

    if (!state.initialExtentSet) {
        const province = [...state.regionLayers.values()].find(
            item => item.feature.properties?.division_type === "province"
        );
        if (province) {
            state.map.fitBounds(province.layer.getBounds(), { padding: [25, 25] });
            state.initialExtentSet = true;
        }
    }
}

export function setAdministrativeLayerVisibility(containerId, type, visible) {
    const state = maps.get(containerId);
    const group = state?.regionGroups[type];
    if (!state || !group) return;
    state.regionVisibility[type] = visible;
    if (visible) group.addTo(state.map);
    else state.map.removeLayer(group);
    updateAdministrativeLabels(state);
}

export function setAnalysisLayerVisibility(containerId, visible) {
    const state = maps.get(containerId);
    if (!state) return;
    state.analysisVisible = visible;
    if (visible) state.analysisLayer.addTo(state.map);
    else state.map.removeLayer(state.analysisLayer);
}

export function setAnalysisMetric(containerId, metric) {
    const state = maps.get(containerId);
    if (state && state.metric !== metric) {
        renderAnalysisFeatures(containerId, state.features, metric, state.filters);
    }
}

export function renderDrainageFeatures(containerId, collection) {
    const state = maps.get(containerId);
    if (!state || state.drainageLoaded || !collection) return;
    state.drainageLayer.addData(collection);
    state.drainageLoaded = true;
}

export function setDrainageLayerVisibility(containerId, visible) {
    const state = maps.get(containerId);
    if (!state || !state.drainageLoaded) return;
    if (visible) state.drainageLayer.addTo(state.map);
    else state.map.removeLayer(state.drainageLayer);
}

export function selectAdministrativeRegion(containerId, regionId) {
    const state = maps.get(containerId);
    const region = state?.regionLayers.get(regionId);
    if (!state || !region) return false;
    region.layer.fire("click");
    return true;
}

export function clearMapSelection(containerId) {
    const state = maps.get(containerId);
    if (!state) return;
    restoreSelectedLayers(state);
}

export function clearAdministrativeSelection(containerId) {
    const state = maps.get(containerId);
    if (!state || !state.selectedRegionLayer) return;
    state.selectedRegionLayer.setStyle(state.selectedRegionStyle);
    state.selectedRegionLayer = null;
    state.selectedRegionStyle = null;
}

export function renderAnalysisFeatures(containerId, features, metric = "risk", filters = {}) {
    const state = maps.get(containerId);
    if (!state) return;
    state.features = features;
    state.metric = metric;
    state.filters = { riskLevel: "", search: "", ...filters };
    state.analysisLayer.clearLayers();
    state.selectedCellLayer = null;
    state.previousCellStyle = null;
    const finiteValues = features
        .map(feature => getNumericValue(feature.properties, metric))
        .filter(value => value !== null);
    const stats = {
        minimum: finiteValues.length ? Math.min(...finiteValues) : 0,
        maximum: finiteValues.length ? Math.max(...finiteValues) : 0,
        filters: state.filters,
        visible: state.analysisVisible
    };
    const geoJsonLayer = L.geoJSON(
        { type: "FeatureCollection", features },
        {
            filter: feature => {
                const properties = feature.properties || {};
                const search = state.filters.search.trim().toLocaleLowerCase();
                const matchesSearch = !search ||
                    String(properties.cell_code || "").toLocaleLowerCase().includes(search) ||
                    String(properties.cell_id || "").includes(search);
                const matchesRisk = !state.filters.riskLevel ||
                    String(properties.risk_level) === state.filters.riskLevel;
                return matchesSearch && matchesRisk;
            },
            style: feature => styleFeature(feature, metric, stats),
            onEachFeature: (feature, layer) => {
                const properties = feature.properties || {};
                layer.bindTooltip(createTooltip(properties, metric), {
                    direction: "top",
                    sticky: true,
                    opacity: 0.96
                });
                layer.on("click", () => {
                    if (state.selectedCellLayer && state.previousCellStyle) {
                        state.selectedCellLayer.setStyle(state.previousCellStyle);
                    }
                    state.selectedCellLayer = layer;
                    state.previousCellStyle = { ...layer.options };
                    layer.setStyle({ color: "#173f70", weight: 2.5, fillOpacity: 0.95 });
                    layer.bringToFront();
                    state.onCellSelect?.(properties);
                });
            }
        }
    );
    geoJsonLayer.addTo(state.analysisLayer);
    if (!state.initialExtentSet) {
        const bounds = state.analysisLayer.getBounds();
        if (bounds.isValid()) {
            state.map.fitBounds(bounds, { padding: [24, 24], maxZoom: 13 });
            state.initialExtentSet = true;
        }
    }
    window.setTimeout(() => state.map.invalidateSize(), 100);
}

export function filterMapFeatures(containerId, filters) {
    const state = maps.get(containerId);
    if (state) renderAnalysisFeatures(containerId, state.features, state.metric, filters);
}

export function fitMapToData(containerId) {
    const state = maps.get(containerId);
    if (!state) return;
    const bounds = state.analysisLayer.getBounds();
    if (bounds.isValid()) state.map.fitBounds(bounds, { padding: [24, 24], maxZoom: 13 });
}

export function resizeMaps() {
    for (const { map } of maps.values()) map.invalidateSize();
}

export function toggleFullscreen(containerId) {
    const container = document.getElementById(containerId);
    if (!container) return;
    if (document.fullscreenElement) {
        document.exitFullscreen();
    } else {
        container.requestFullscreen?.();
    }
}
