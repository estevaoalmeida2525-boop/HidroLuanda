import * as echarts from "echarts";

const instances = new Map();
const riskColors = ["#22a06b", "#e5a000", "#e66b32", "#d64550"];
const axisColor = "#718096";
const gridColor = "#edf1f5";

function chart(id, option) {
    const element = document.getElementById(id);
    if (!element || element.clientWidth === 0 || element.clientHeight === 0) return;
    let instance = instances.get(id);
    if (!instance) {
        instance = echarts.init(element);
        instances.set(id, instance);
    }
    instance.setOption(option, true);
    instance.resize();
}

function baseGrid(bottom = 34) {
    return { top: 24, right: 24, bottom, left: 48, containLabel: true };
}

function commonAxis() {
    return {
        axisLine: { lineStyle: { color: "#dce3eb" } },
        axisLabel: { color: axisColor, fontSize: 10 },
        splitLine: { lineStyle: { color: gridColor, type: "dashed" } }
    };
}

function dates(records) {
    return records.map(item => item.date.slice(5).replace("-", "/"));
}

export function renderOverviewRiskChart(features) {
    const distribution = [1, 2, 3, 4].map(level =>
        features.filter(feature => feature.properties?.risk_level === level).length
    );
    chart("overview-risk-chart", {
        color: riskColors,
        tooltip: { trigger: "item", formatter: "{b}: {c} células" },
        grid: baseGrid(28),
        xAxis: {
            type: "category",
            data: ["Baixo", "Moderado", "Alto", "Muito alto"],
            ...commonAxis(),
            axisLabel: { color: axisColor, fontSize: 10, interval: 0 }
        },
        yAxis: { type: "value", minInterval: 1, ...commonAxis() },
        series: [{ type: "bar", data: distribution, barMaxWidth: 42, itemStyle: { borderRadius: [5, 5, 0, 0] } }]
    });
}

export function renderOverviewTrend(records) {
    chart("overview-trend-chart", {
        color: ["#2563eb", "#e5a000", "#22a06b"],
        tooltip: { trigger: "axis" },
        legend: { top: 0, right: 8, textStyle: { color: axisColor, fontSize: 10 } },
        grid: baseGrid(46),
        xAxis: { type: "category", data: dates(records), ...commonAxis() },
        yAxis: [
            { type: "value", name: "mm", ...commonAxis() },
            { type: "value", name: "Índice", min: 0, max: 1, ...commonAxis() }
        ],
        series: [
            { name: "Chuva média", type: "bar", data: records.map(item => item.average_rainfall_mm), barMaxWidth: 24 },
            { name: "Risco médio", type: "line", yAxisIndex: 1, smooth: true, symbolSize: 6, data: records.map(item => item.average_risk) },
            { name: "Risco máximo", type: "line", yAxisIndex: 1, smooth: true, symbol: "none", lineStyle: { type: "dashed" }, data: records.map(item => item.maximum_risk) }
        ]
    });
}

export function renderRainfallCharts(records, selectedDate, thresholds) {
    const dailyThresholds = thresholds.find(item => item.hours === 24);
    chart("rain-daily-chart", {
        color: ["#2563eb", "#90bdf4"],
        tooltip: { trigger: "axis", valueFormatter: value => value == null ? "Sem dados" : `${Number(value).toFixed(2)} mm` },
        legend: { top: 0, right: 8, textStyle: { color: axisColor, fontSize: 10 } },
        grid: baseGrid(44),
        xAxis: { type: "category", data: dates(records), ...commonAxis() },
        yAxis: { type: "value", name: "mm", ...commonAxis() },
        series: [
            { name: "Média diária", type: "bar", data: records.map(item => item.average_rainfall_mm), barMaxWidth: 28 },
            {
                name: "Máximo espacial",
                type: "line",
                data: records.map(item => item.maximum_rainfall_mm),
                smooth: true,
                symbolSize: 6,
                markLine: {
                    symbol: "none",
                    lineStyle: { type: "dashed", opacity: 0.6 },
                    label: { fontSize: 9, formatter: "{b}" },
                    data: dailyThresholds ? [
                        { name: "P90 (24h)", yAxis: dailyThresholds.p90_mm },
                        { name: "P95 (24h)", yAxis: dailyThresholds.p95_mm },
                        { name: "P99 (24h)", yAxis: dailyThresholds.p99_mm }
                    ] : []
                }
            }
        ]
    });
    const hourlyThresholds = thresholds.find(item => item.hours === 1);
    chart("rain-hourly-chart", {
        color: ["#6d55bf"],
        tooltip: { trigger: "axis", valueFormatter: value => value == null ? "Sem dados" : `${Number(value).toFixed(2)} mm` },
        grid: baseGrid(34),
        xAxis: { type: "category", data: dates(records), ...commonAxis() },
        yAxis: { type: "value", name: "mm", ...commonAxis() },
        series: [{
            name: "Máximo horário espacial",
            type: "bar",
            data: records.map(item => item.maximum_hourly_rainfall_mm),
            barMaxWidth: 26,
            markLine: {
                symbol: "none",
                lineStyle: { type: "dashed", opacity: 0.6 },
                label: { fontSize: 9, formatter: "{b}" },
                data: hourlyThresholds ? [
                    { name: "P90 (1h)", yAxis: hourlyThresholds.p90_mm },
                    { name: "P95 (1h)", yAxis: hourlyThresholds.p95_mm },
                    { name: "P99 (1h)", yAxis: hourlyThresholds.p99_mm }
                ] : []
            }
        }]
    });
    const selected = records.find(item => item.date === selectedDate) || records[records.length - 1];
    chart("rain-antecedent-chart", {
        color: ["#8b5cf6", "#2563eb", "#22a06b"],
        tooltip: { trigger: "axis", valueFormatter: value => value == null ? "Sem dados" : `${Number(value).toFixed(2)} mm` },
        legend: { top: 4, textStyle: { color: axisColor, fontSize: 9 } },
        grid: { ...baseGrid(36), top: 42 },
        xAxis: { type: "category", data: ["3 dias", "7 dias", "14 dias"], ...commonAxis() },
        yAxis: { type: "value", name: "mm", ...commonAxis() },
        series: [{
            name: "Média antecedente",
            type: "bar",
            data: selected
                ? [selected.average_antecedent_3d_mm, selected.average_antecedent_7d_mm, selected.average_antecedent_14d_mm]
                : [null, null, null],
            barMaxWidth: 38
        }]
    });
}

export function renderSusceptibilityCharts(summary, features) {
    const classes = summary.classes;
    chart("sus-class-chart", {
        color: ["#71b98a", "#d5b445", "#e28b52", "#bc4c55"],
        tooltip: { trigger: "axis", formatter: params => `${params[0].name}: ${params[0].value} células` },
        grid: baseGrid(34),
        xAxis: { type: "category", data: classes.map(item => item.level), ...commonAxis(), axisLabel: { color: axisColor, fontSize: 10, interval: 0 } },
        yAxis: { type: "value", minInterval: 1, ...commonAxis() },
        series: [{ type: "bar", data: classes.map(item => item.count), barMaxWidth: 42, itemStyle: { borderRadius: [5, 5, 0, 0] } }]
    });
    const available = features
        .map(feature => feature.properties?.susceptibility)
        .filter(value => value !== null && value !== undefined && Number.isFinite(Number(value)))
        .map(Number);
    const bins = Array.from({ length: 10 }, (_, index) => ({
        label: `${(index / 10).toFixed(1)}–${((index + 1) / 10).toFixed(1)}`,
        count: 0
    }));
    for (const value of available) {
        bins[Math.min(9, Math.floor(value * 10))].count += 1;
    }
    chart("sus-histogram", {
        color: ["#3c82c4"],
        tooltip: { trigger: "axis", formatter: params => `${params[0].name}: ${params[0].value} células` },
        grid: { ...baseGrid(50), bottom: 56 },
        xAxis: { type: "category", data: bins.map(item => item.label), ...commonAxis(), axisLabel: { color: axisColor, fontSize: 9, rotate: 35, interval: 0 } },
        yAxis: { type: "value", minInterval: 1, ...commonAxis() },
        series: [{ type: "bar", data: bins.map(item => item.count), barMaxWidth: 22 }]
    });
}

export function renderAnalysisCharts(riskRecords, features) {
    chart("analysis-trend-chart", {
        color: ["#2563eb", "#e5a000", "#22a06b"],
        tooltip: { trigger: "axis", valueFormatter: value => value == null ? "Sem dados" : Number(value).toFixed(3) },
        legend: { top: 0, right: 8, textStyle: { color: axisColor, fontSize: 10 } },
        grid: { ...baseGrid(42), top: 34 },
        xAxis: { type: "category", data: dates(riskRecords), ...commonAxis() },
        yAxis: { type: "value", min: 0, max: 1, ...commonAxis() },
        series: [
            { name: "Risco médio", type: "line", data: riskRecords.map(item => item.average_risk), smooth: true, symbolSize: 6 },
            { name: "Perigo médio", type: "line", data: riskRecords.map(item => item.average_danger), smooth: true, symbol: "none" },
            { name: "Susceptibilidade média", type: "line", data: riskRecords.map(item => item.average_susceptibility), smooth: true, symbol: "none" }
        ]
    });
    const counts = [1, 2, 3, 4].map(level =>
        features.filter(feature => feature.properties?.risk_level === level).length
    );
    chart("analysis-level-chart", {
        color: riskColors,
        tooltip: { trigger: "item", formatter: "{b}: {c} células" },
        legend: { bottom: 0, textStyle: { color: axisColor, fontSize: 9 } },
        series: [{
            type: "pie",
            radius: ["48%", "74%"],
            center: ["50%", "45%"],
            label: { show: false },
            data: ["Baixo", "Moderado", "Alto", "Muito alto"].map((name, index) => ({ name, value: counts[index] }))
        }]
    });
}

export function resizeAnalyticsCharts() {
    for (const [id, instance] of instances) {
        const element = document.getElementById(id);
        if (element?.clientWidth && element.clientHeight) instance.resize();
    }
}
