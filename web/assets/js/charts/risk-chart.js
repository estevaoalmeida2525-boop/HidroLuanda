import * as echarts from "echarts";

let chartInstance = null;

export function renderRiskChart(elementId, dailyRisk) {
    const element = document.getElementById(elementId);

    if (!element || element.clientWidth === 0 || element.clientHeight === 0) {
        return;
    }

    if (!chartInstance) {
        chartInstance = echarts.init(element);
    }

    const records = Array.isArray(dailyRisk)
        ? dailyRisk
        : [];

    const dates = records.map(item => item.date);

    const riskValues = records.map(item => item.risk);
    const dangerValues = records.map(item => item.danger);
    const susceptibilityValues = records.map(
        item => item.susceptibility
    );

    chartInstance.setOption({
        animationDuration: 450,

        color: [
            "#245b91",
            "#e39a36",
            "#2b9b79"
        ],

        tooltip: {
            trigger: "axis",
            backgroundColor: "#ffffff",
            borderColor: "#e5eaf0",
            textStyle: {
                color: "#26364a",
                fontSize: 11
            },
            valueFormatter: value => (
                value === null || value === undefined
                    ? "Sem dados"
                    : Number(value).toFixed(3)
            )
        },

        legend: {
            bottom: 0,
            itemWidth: 9,
            itemHeight: 9,
            textStyle: {
                fontSize: 9,
                color: "#718096"
            }
        },

        grid: {
            top: 15,
            right: 12,
            bottom: 43,
            left: 42
        },

        xAxis: {
            type: "category",
            boundaryGap: false,
            data: dates,
            axisLine: {
                lineStyle: {
                    color: "#e5eaf0"
                }
            },
            axisLabel: {
                color: "#718096",
                fontSize: 9,
                formatter: value => {
                    const parts = value.split("-");
                    return `${parts[2]}/${parts[1]}`;
                }
            }
        },

        yAxis: {
            type: "value",
            min: 0,
            max: 1,
            interval: 0.25,
            axisLabel: {
                color: "#718096",
                fontSize: 9,
                formatter: value => value.toFixed(2)
            },
            splitLine: {
                lineStyle: {
                    color: "#edf1f5",
                    type: "dashed"
                }
            }
        },

        series: [
            {
                name: "Risco",
                type: "line",
                data: riskValues,
                smooth: true,
                symbol: "circle",
                symbolSize: 6,
                lineStyle: {
                    width: 3
                },
                areaStyle: {
                    opacity: 0.08
                }
            },
            {
                name: "Perigo",
                type: "line",
                data: dangerValues,
                smooth: true,
                symbol: "none",
                lineStyle: {
                    width: 1.5,
                    type: "dashed"
                }
            },
            {
                name: "Susceptibilidade",
                type: "line",
                data: susceptibilityValues,
                smooth: true,
                symbol: "none",
                lineStyle: {
                    width: 1.5,
                    type: "dotted"
                }
            }
        ]
    }, true);

    chartInstance.resize();
}

export function resizeRiskChart() {
    chartInstance?.resize();
}

export function clearRiskChart(elementId) {
    const element = document.getElementById(elementId);
    if (!element) return;
    const instance = echarts.getInstanceByDom(element);
    instance?.dispose();
    if (instance === chartInstance) chartInstance = null;
    element.replaceChildren();
    const emptyState = document.createElement("span");
    emptyState.className = "chart-empty-state";
    emptyState.textContent = "Sem evolução diária disponível.";
    element.append(emptyState);
}
