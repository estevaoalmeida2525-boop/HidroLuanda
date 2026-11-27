import * as echarts from "echarts";
import { clearRiskChart, renderRiskChart } from "../charts/risk-chart.js";

function setText(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}

function formatNumber(value, digits = 2) {
    if (value === null || value === undefined) {
        return "Sem dados";
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return "Sem dados";
    }

    return number.toLocaleString("pt-PT", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
    });
}

function formatRisk(value) {
    return value === null || value === undefined
        ? "Sem dados"
        : formatNumber(value, 3);
}

function riskColor(level) {
    const colors = {
        1: "#22a06b",
        2: "#e5a000",
        3: "#e66b32",
        4: "#d64550"
    };

    return colors[level] || "#8a96a5";
}

function updateRiskBadge(level, label) {
    const element = document.getElementById("cell-risk-label");

    if (!element) {
        return;
    }

    element.textContent = label || "Sem dados";

    element.classList.remove(
        "low",
        "moderate",
        "high",
        "very-high"
    );

    const classes = {
        1: "low",
        2: "moderate",
        3: "high",
        4: "very-high"
    };

    if (classes[level]) {
        element.classList.add(classes[level]);
    }
}

function updateGauge(value, level) {
    const gauge = document.getElementById("risk-gauge");

    if (!gauge) {
        return;
    }

    if (value === null || value === undefined) {
        gauge.style.background =
            "conic-gradient(#e9eef4 0deg 360deg)";

        setText("cell-risk-value", "—");
        return;
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        gauge.style.background =
            "conic-gradient(#e9eef4 0deg 360deg)";

        setText("cell-risk-value", "—");
        return;
    }

    const normalized = Math.min(1, Math.max(0, number));
    const degrees = normalized * 360;
    const color = riskColor(level);

    gauge.style.background =
        `conic-gradient(${color} 0deg ${degrees}deg, #e9eef4 ${degrees}deg 360deg)`;

    setText("cell-risk-value", normalized.toFixed(3));
}

export function renderCellDetails(detail, selectedDate) {
    const empty = document.getElementById("empty-selection");
    const information = document.getElementById("cell-information");

    if (!detail || !information || !empty) {
        return;
    }

    empty.classList.add("hidden");
    information.classList.remove("hidden");

    setText("cell-code", detail.cell_code || "Sem identificação");

    const location = detail.location || {};
    const administrativeLocation = detail.administrative_location || {};
    const terrain = detail.terrain || {};
    const summary = detail.risk_summary || {};

    setText("cell-latitude", formatNumber(location.latitude, 6));
    setText("cell-longitude", formatNumber(location.longitude, 6));
    setText("cell-province", administrativeLocation.province || "Não identificado");
    setText("cell-municipality", administrativeLocation.municipality || "Não disponível na fonte");
    setText("cell-district", administrativeLocation.district || "Não disponível na fonte");
    setText("cell-commune", administrativeLocation.commune || "Não disponível na fonte");
    setText("cell-neighborhood", administrativeLocation.neighborhood || "Não disponível na fonte");

    setText("cell-altitude",
        terrain.altitude_m === null ||
        terrain.altitude_m === undefined
            ? "Sem dados"
            : `${formatNumber(terrain.altitude_m, 1)} m`
    );

    setText("cell-slope",
        terrain.slope_deg === null ||
        terrain.slope_deg === undefined
            ? "Sem dados"
            : `${formatNumber(terrain.slope_deg, 3)}°`
    );

    setText("cell-relative-elevation",
        terrain.relative_elevation_m === null ||
        terrain.relative_elevation_m === undefined
            ? "Sem dados"
            : `${formatNumber(terrain.relative_elevation_m, 2)} m`
    );

    setText("cell-flow",
        terrain.flow_accumulation === null ||
        terrain.flow_accumulation === undefined
            ? "Sem dados"
            : formatNumber(terrain.flow_accumulation, 0)
    );

    setText("cell-twi", formatNumber(terrain.twi, 3));
    setText("cell-susceptibility", formatRisk(detail.susceptibility));

    setText("cell-days", String(summary.available_days ?? 0));
    setText("cell-average-risk", formatRisk(summary.average_risk));
    setText("cell-maximum-risk", formatRisk(summary.maximum_risk));

    const records = Array.isArray(detail.daily_risk)
        ? detail.daily_risk
        : [];

    const selectedRecord = records.find(
        item => item.date === selectedDate
    );

    if (selectedRecord) {
        updateGauge(
            selectedRecord.risk,
            selectedRecord.risk_level
        );

        updateRiskBadge(
            selectedRecord.risk_level,
            selectedRecord.risk_label
        );
    } else {
        updateGauge(null, null);
        updateRiskBadge(null, "Sem dados");
    }

    if (records.length > 0) {
        renderRiskChart("cell-risk-chart", records);
    } else {
        clearRiskChart("cell-risk-chart");
    }
}
