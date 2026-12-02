import type { PlotlyInstance } from '../model/chart.types'
import type { PointExp } from '../../../entities/main/model/plot.store'

export function renderParetoFront(
    plotly: PlotlyInstance,
    element: HTMLElement, 
    result: { 
        "objective_names": string[],
        "all_points": Record<string, any>[], 
        "pareto_points": Record<string, any>[]
    },
    configurations: PointExp[],
    onlyShowParetoFront: boolean,
    objectiveCount: number
) {

    if (result == undefined || result.objective_names.length === 0) {
        plotly.purge(element)
        return
    }
    const allTrace = {
        x: result.all_points.map(p => p.x),
        y: result.all_points.map(p => p.y),
        mode: "markers" as const,
        type: "scatter" as const,
        name: "Runs",
        marker: {
            size: 8,
            color: "gray"
        },
        text: result.all_points.map(p => `Configuration ${configurations[p.number]['measured points']}`),
        hovertemplate:
            "%{text}<br>" +
            result.objective_names[0] +
            ": %{x}<br>" +
            result.objective_names[1] +
            ": %{y}<extra></extra>"
    }

    const paretoTrace = {
        x: result.pareto_points.map(p => p.x),
        y: result.pareto_points.map(p => p.y),
        mode: "markers" as const,
        type: "scatter" as const,
        name: objectiveCount >= 3 ? `Pareto front (all ${objectiveCount} objectives)` : "Pareto front",
        marker: {
            size: 10,
            color: "red",
            symbol: "diamond"
        },
        text: result.pareto_points.map(p => `Configuration ${configurations[p.number]['measured points']}`),
        hovertemplate:
            "%{text}<br>" +
            result.objective_names[0] +
            ": %{x}<br>" +
            result.objective_names[1] +
            ": %{y}<extra></extra>"
    }

    const layout = {
        autosize: true,
        title: {
            text: "Pareto Front"
        },
        xaxis: {
            title: {
                text: result.objective_names[0]
            }
        },
        yaxis: {
            title: {
                text: result.objective_names[1]
            }
        },
        hovermode: "closest" as const,
        showlegend: true
    }

    const data = onlyShowParetoFront
    ? [paretoTrace]
    : [allTrace, paretoTrace]
    
    plotly.react(element, data, layout);
}