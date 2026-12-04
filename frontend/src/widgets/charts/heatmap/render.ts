import type { Data, Layout } from 'plotly.js'
import type { PlotlyInstance } from '../model/chart.types'
import { theme } from '../model/heatmap-theme'
import { hoverOfCell } from '../model/cell-hover'
import type { PointExp } from '../../../entities/main/model/plot.store'
import type { ParameterSpec } from '../../../entities/experiment/model/experiment.model'
import { DataTransformer } from '../../../entities/experiment/lib/data.transformer'
import { axisValues } from '../../../entities/experiment/lib/search-space'
import { INACTIVE_LABEL } from '../../../entities/experiment/lib/inactive'
import { cleanIdentifier } from '../../../shared/lib'

// the label of a configuration's value on an axis; a configuration without the parameter is drawn at the inactive label
function labelOf(configuration: PointExp, parameter: string): string {
    const value = configuration.parameters[parameter]
    return value === undefined ? INACTIVE_LABEL : cleanIdentifier(value)
}

// the categories of a parameter in their order, with an inactive one placed first if a configuration lacks the parameter
function axisOf(parameter: string, configurations: PointExp[], specsByName: Record<string, ParameterSpec>): string[] {
    const spec = specsByName[parameter]
    const categories = (spec ? axisValues(spec) : []).map(cleanIdentifier)
    const hasInactive = configurations.some(configuration => configuration.parameters[parameter] === undefined)
    return hasInactive ? [INACTIVE_LABEL, ...categories] : categories
}

export function renderHeatmap(
    plotly: PlotlyInstance,
    element: HTMLElement,
    configurations: PointExp[],
    param1: string,
    param2: string,
    objective: string,
    specsByName: Record<string, ParameterSpec>,
    solution: PointExp | null
) {
    if (configurations.length === 0) {
        plotly.purge(element)
        return
    }

    const y = axisOf(param1, configurations, specsByName)
    const x = axisOf(param2, configurations, specsByName)

    // a cell fixes the values of two parameters only, so configurations that differ in the others share it
    const configurationsOfCell = new Map<string, PointExp[]>()
    for (const configuration of configurations) {
        const key = `${labelOf(configuration, param1)},${labelOf(configuration, param2)}`
        const configurationsOfThisCell = configurationsOfCell.get(key)
        if (configurationsOfThisCell) configurationsOfThisCell.push(configuration)
        else configurationsOfCell.set(key, [configuration])
    }
    const means = new Map<string, number>()
    configurationsOfCell.forEach((cell, key) =>
        means.set(key, cell.reduce((sum, configuration) => sum + configuration.results[objective], 0) / cell.length))
    const hovers = y.map(yLabel => x.map(xLabel => hoverOfCell(configurationsOfCell.get(`${yLabel},${xLabel}`) ?? [], objective)))

    const data: Data[] = [
        { // the cells: the mean result of the configurations at the two values, with the configurations in the hover
            type: theme.value.type as 'heatmap',
            z: DataTransformer.buildZMatrix(x, y, means),
            x,
            y,
            customdata: hovers,
            hoverongaps: false,
            hovertemplate:
                `${cleanIdentifier(param1)}: %{y}<br>` +
                `${cleanIdentifier(param2)}: %{x}<br>` +
                `${objective} (mean): %{z}<br>` +
                '%{customdata}<extra></extra>',
            colorscale: theme.value.color,
            zsmooth: theme.value.smooth as 'fast' | 'best' | false
        },
        { // measured configurations: the cell beneath answers their hover
            type: 'scatter',
            mode: 'markers',
            hoverinfo: 'skip',
            marker: { color: 'grey', size: 7, symbol: 'cross' },
            x: configurations.map(configuration => labelOf(configuration, param2)),
            y: configurations.map(configuration => labelOf(configuration, param1))
        },
        { // the solution: the cell beneath answers its hover
            type: 'scatter',
            mode: 'markers',
            hoverinfo: 'skip',
            showlegend: false,
            marker: { color: 'Gold', size: 16, symbol: 'star' },
            x: solution ? [labelOf(solution, param2)] : [],
            y: solution ? [labelOf(solution, param1)] : []
        }
    ]

    const layout: Partial<Layout> = {
        margin: { l: 220 },
        title: { text: 'Heat map results' },
        autosize: true,
        showlegend: false,
        xaxis: {
            title: { text: cleanIdentifier(param2) },
            type: 'category',
            autorange: true,
            range: [-0.5, x.length - 0.5],
            showgrid: true,
            categoryorder: 'array',
            categoryarray: x
        },
        yaxis: {
            title: { text: cleanIdentifier(param1) },
            type: 'category',
            autorange: true,
            range: [-0.5, y.length - 0.5],
            showgrid: true,
            categoryorder: 'array',
            categoryarray: y
        }
    }

    plotly.react(element, data, layout)
}
