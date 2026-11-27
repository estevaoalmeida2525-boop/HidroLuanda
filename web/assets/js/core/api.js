const isLocalDevelopment =
    ["localhost", "127.0.0.1"].includes(window.location.hostname) &&
    window.location.port !== "8000";

const API_BASE = isLocalDevelopment
    ? `${window.location.protocol}//${window.location.hostname}:8000/api/v1`
    : "/api/v1";
const CACHE_DURATION_MS = 30_000;
const cache = new Map();
const pendingRequests = new Map();

async function request(path, { refresh = false } = {}) {
    const url = `${API_BASE}${path}`;
    const cached = cache.get(url);

    if (!refresh && cached && Date.now() - cached.timestamp < CACHE_DURATION_MS) {
        return cached.value;
    }

    if (!refresh && pendingRequests.has(url)) {
        return pendingRequests.get(url);
    }

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 20_000);
    const promise = fetch(url, {
        headers: { Accept: "application/json" },
        signal: controller.signal
    }).then(async response => {
        let payload;

        try {
            payload = await response.json();
        } catch {
            payload = null;
        }

        if (!response.ok) {
            const detail = payload?.detail;
            const message = typeof detail === "string"
                ? detail
                : `Erro HTTP ${response.status}`;
            throw new Error(message);
        }

        cache.set(url, { timestamp: Date.now(), value: payload });
        return payload;
    }).catch(error => {
        if (error.name === "AbortError") {
            throw new Error("A consulta demorou demasiado. Tente novamente.");
        }
        if (error instanceof TypeError) {
            throw new Error("Não foi possível contactar a API. Verifique se o servidor está activo.");
        }
        throw error;
    }).finally(() => {
        window.clearTimeout(timeout);
        pendingRequests.delete(url);
    });

    pendingRequests.set(url, promise);
    return promise;
}

export function getOverview(options) {
    return request("/dashboard/overview", options);
}

export function getAnalyticsSummary(options) {
    return request("/analysis/summary", options);
}

export function getAnalysisMap(date, options) {
    const query = date ? `?date=${encodeURIComponent(date)}` : "";
    return request(`/analysis/map${query}`, options);
}

export function getHealth(options) {
    return request("/health", options);
}

export function getRiskMap(date, options) {
    const query = date
        ? `?date=${encodeURIComponent(date)}&limit=2000&offset=0`
        : "?limit=2000&offset=0";

    return request(`/risk/map${query}`, options);
}

export function getCellDetail(cellId, options) {
    return request(`/risk/cells/${encodeURIComponent(cellId)}`, options);
}

export function getAdministrativeRegions(options) {
    return request("/administrative/regions", options);
}

export function getRegionStatistics(regionId, date, options) {
    const query = date ? `?date=${encodeURIComponent(date)}` : "";
    return request(
        `/administrative/regions/${encodeURIComponent(regionId)}/statistics${query}`,
        options
    );
}

export function getDrainageLayer(options) {
    return request("/administrative/drainage", options);
}
