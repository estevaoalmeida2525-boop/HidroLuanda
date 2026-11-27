function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
}

function formatNumber(value, digits = 2) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return "Sem dados";
    }
    return Number(value).toLocaleString("pt-PT", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
    });
}

function formatCoverage(value) {
    return value === null || value === undefined
        ? "Sem dados"
        : `${formatNumber(value, 1)}%`;
}

function typeLabel(type, level) {
    const labels = {
        province: "Província",
        municipality: "Município",
        urban_district: "Distrito urbano",
        administrative_subdivision: `Subdivisão administrativa · nível ${level}`
    };
    return labels[type] || "Divisão administrativa";
}

export function renderRegionDetails(properties, statistics) {
    const region = statistics?.region || properties;
    setText("region-name", region.name || "Sem identificação");
    setText("region-type", typeLabel(region.division_type, region.admin_level));
    setText(
        "region-municipality",
        region.division_type === "municipality"
            ? region.name
            : region.municipality_name || "Não disponível na fonte"
    );
    setText(
        "region-code",
        region.osm_relation_id == null
            ? "Não disponível"
            : `OpenStreetMap · ${region.osm_relation_id}`
    );
    setText("region-area", `${formatNumber(region.area_km2, 2)} km²`);
    setText("region-cell-count", formatNumber(statistics?.total_cells, 0));
    setText("region-risk-count", formatNumber(statistics?.assessed_cells, 0));
    setText("region-risk-coverage", formatCoverage(statistics?.risk_coverage_pct));
    setText(
        "region-susceptibility-coverage",
        formatCoverage(statistics?.susceptibility_coverage_pct)
    );
    setText("region-analysis-date", statistics?.analysis_date || "Sem dados");
    setText("region-average-risk", formatNumber(statistics?.average_risk, 3));
    setText("region-maximum-risk", formatNumber(statistics?.maximum_risk, 3));

    const distribution = document.getElementById("region-risk-distribution");
    if (!distribution) return;
    distribution.replaceChildren();
    const classes = statistics?.risk_class_distribution || [];
    if (!classes.length) {
        distribution.textContent = "Sem dados de risco para esta região e data.";
        return;
    }
    for (const item of classes) {
        const row = document.createElement("div");
        row.className = "detail-row";
        const label = document.createElement("span");
        label.textContent = item.label;
        const count = document.createElement("strong");
        count.textContent = formatNumber(item.count, 0);
        row.append(label, count);
        distribution.append(row);
    }
}
