import type { Data, Layout } from 'plotly.js'
import type { PlotlyInstance } from '../model/chart.types'
import type { ParameterSpec } from "../../../entities/experiment/model/experiment.model";
import type { PointExp } from "../../../entities/main/model/plot.store";
import { cleanIdentifier } from "../../../shared/lib";
import { formatResult, hoverOfCell } from "../model/cell-hover";

// a cell of the contour that has trials: its position, the mean result of its trials, and these trials as indices
// into the trials that were sent to the plot service
interface MeasuredCell {
    x: number
    y: number
    mean: number
    trials: number[]
}

// the value of an axis position in a hover: the category at that position, or the number itself
function labelOfPosition(position: number, categories: string[] | undefined): string {
    return categories ? cleanIdentifier(categories[position]) : formatResult(position)
}

// the hover of a measured cell: its position, its mean, and its configurations
function hoverOfMeasuredCell(
    cell: MeasuredCell,
    contour: { x_name: string, y_name: string, x_categories?: string[], y_categories?: string[], objective_name: string },
    trials: PointExp[]
): string {
    return [
        `${cleanIdentifier(contour.x_name)}: ${labelOfPosition(cell.x, contour.x_categories)}`,
        `${cleanIdentifier(contour.y_name)}: ${labelOfPosition(cell.y, contour.y_categories)}`,
        `${contour.objective_name} (mean): ${formatResult(cell.mean)}`,
        hoverOfCell(cell.trials.map(index => trials[index]), contour.objective_name)
    ].join('<br>')
}

function getParameterValues(
    parameter: string,
    specsByName: Record<string, ParameterSpec>
) {
    const spec = specsByName[parameter];

    if (!spec) {
        return {
            values: []
        };
    }

    // Ordinal parameter
    if (
        spec.Type === "OrdinalHyperparameter" &&
        Array.isArray(spec.Categories)
    ) {
        const categories = spec.Categories;

        return {
            values: categories.map(
                (_: string, index: number) => index
            ),
            tickvals: categories.map(
                (_: string, index: number) => index
            ),
            ticktext: categories.map((category: string) => {
                const name = category.split(".").pop() ?? category;
                return name.replace(/_/g, " ");
            })
        };
    }

    // Categorical parameter
    if (Array.isArray(spec.Categories)) {
        const categories = spec.Categories;

        return {
            values: categories.map(
                (_: string, index: number) => index
            ),
            tickvals: categories.map(
                (_: string, index: number) => index
            ),
            ticktext: categories.map((category: string) =>
                String(category).replace(/_/g, " ")
            )
        };
    }

    return {
        values: []
    };
}

export function renderContour(
    plotly: PlotlyInstance,
    element: HTMLElement,
    result: {
        contour: {
            x: number[],
            y: number[],
            z: (number | null)[][],
            x_name: string,
            y_name: string,
            x_categories?: string[],
            y_categories?: string[],
            objective_name: string,
            measured_cells: MeasuredCell[]
        }
    } | Record<string, never>,
    specsByName: Record<string, ParameterSpec>,
    trials: PointExp[],
    solution: PointExp | null
) {
    if (result.contour == undefined || Object.keys(result.contour).length === 0) {
        plotly.purge(element)
        return
    }

    const xValues = getParameterValues(
        result.contour.x_name,
        specsByName
    );

    const yValues = getParameterValues(
        result.contour.y_name,
        specsByName
    );

    const trace: Data = {
        type: "contour",
        x: result.contour.x,
        y: result.contour.y,
        z: result.contour.z,
        // between the markers the values are interpolated: the markers carry the hover
        hoverinfo: "skip",
        colorscale: "Portland",
        contours: {
            coloring: "heatmap",
            showlabels: false
        },
        colorbar: {
            title: {
                text: result.contour.objective_name
            }
        }
    };

    const cells = result.contour.measured_cells
    const measured: Data = {
        type: "scatter",
        mode: "markers",
        marker: { color: "grey", size: 7, symbol: "cross" },
        x: cells.map(cell => cell.x),
        y: cells.map(cell => cell.y),
        customdata: cells.map(cell => hoverOfMeasuredCell(cell, result.contour, trials)),
        hovertemplate: "%{customdata}<extra></extra>"
    };

    // the solution is marked on the marker of its cell
    const solutionIndex = solution ? trials.indexOf(solution) : -1
    const solutionCells = cells.filter(cell => cell.trials.includes(solutionIndex))
    const star: Data = {
        type: "scatter",
        mode: "markers",
        hoverinfo: "skip",
        marker: { color: "Gold", size: 16, symbol: "star" },
        x: solutionCells.map(cell => cell.x),
        y: solutionCells.map(cell => cell.y)
    };

    const layout: Partial<Layout> = {
        title: {
            text: "Contour Plot"
        },
        autosize: true,
        showlegend: false,
        hovermode: "closest",
        xaxis: {
            tickvals: xValues.tickvals,
            ticktext: xValues.ticktext,
            title: {
                text: cleanIdentifier(result.contour.x_name)
            }
        },
        yaxis: {
            tickvals: yValues.tickvals,
            ticktext: yValues.ticktext,
            title: {
                text: cleanIdentifier(result.contour.y_name)
            }
        }
    };

    plotly.react(element, [trace, measured, star], layout);
}