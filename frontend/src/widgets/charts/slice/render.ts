import type { Data, Layout } from 'plotly.js'
import type { PlotlyInstance } from '../model/chart.types'
import type { PointExp } from "../../../entities/main/model/plot.store";
import type { ParameterSpec } from "../../../entities/experiment/model/experiment.model";
import { cleanIdentifier, cleanValue } from "../../../shared/lib";
import {
    INACTIVE_INDEX,
    INACTIVE_LABEL,
    inactivePosition,
    numericTicksWithInactive
} from "../../../entities/experiment/lib/inactive";

export function renderSlice(
    plotly: PlotlyInstance,
    element: HTMLElement,
    allRes: PointExp[],
    sliceParam: string,
    sliceObjective: string,
    specsByName: Record<string, ParameterSpec>
) {
    if (
        allRes.length === 0 ||
        !sliceParam ||
        !sliceObjective
    ) {
        plotly.purge(element);
        return;
    }

    const spec = specsByName[sliceParam];

    const isOrdinal =
        spec?.Type === "OrdinalHyperparameter";

    const isNumeric =
        spec?.Type === "FloatHyperparameter" ||
        spec?.Type === "IntegerHyperparameter";

    // a trial without the parameter is one in which it is inactive
    const hasInactive = allRes.some(
        point => point.configurations[sliceParam] === undefined
    );

    const categories: string[] =
        isOrdinal && Array.isArray(spec.Categories)
            ? spec.Categories
            : [];

    let xValues: (string | number)[];

    if (isOrdinal) {
        // Map the categories to their position in the defined order
        const categoryIndex = new Map<string, number>(
            categories.map((category: string, index: number) => [
                category,
                index
            ])
        );

        xValues = allRes.map(point =>
            categoryIndex.get(
                String(point.configurations[sliceParam])
            ) ?? INACTIVE_INDEX
        );
    } else if (isNumeric) {
        xValues = allRes.map(
            point => point.configurations[sliceParam] ?? inactivePosition(spec)
        );
    } else {
        xValues = allRes.map(
            point => cleanValue(point.configurations[sliceParam] ?? spec?.Inactive)
        );
    }

    const trace: Data = {
        type: "scatter",
        mode: "markers",

        x: xValues,

        y: allRes.map(
            point => Number(point.results[sliceObjective])
        ),

        text: allRes.map(
            point => `Configuration ${point['measured points']}`
        ),

        hovertemplate:
            "%{text}<br>" +
            `${cleanIdentifier(sliceParam)}: %{customdata}<br>` +
            `${sliceObjective}: %{y}<extra></extra>`,

        customdata: allRes.map(
            point => cleanValue(point.configurations[sliceParam] ?? INACTIVE_LABEL)
        ),

        marker: {
            size: 8,
            color: allRes.map(point => point['measured points']),
            colorscale: "Portland",
            showscale: true,
            colorbar: {
                title: {
                    text: "Configuration"
                }
            }
        },

        showlegend: false
    };

    const layout: Partial<Layout> = {
        title: {
            text: "Slice Plot"
        },
        autosize: true,
        hovermode: "closest",

        xaxis: {
            title: {
                text: cleanIdentifier(sliceParam)
            },

            ...(isOrdinal
                ? {
                    tickmode: "array" as const,
                    tickvals: [
                        ...(hasInactive ? [INACTIVE_INDEX] : []),
                        ...categories.map(
                            (_: string, index: number) => index
                        )
                    ],
                    ticktext: [
                        ...(hasInactive ? [INACTIVE_LABEL] : []),
                        ...categories.map(
                            (category: string) => cleanIdentifier(category)
                        )
                    ]
                }
                : isNumeric && hasInactive
                    ? {
                        tickmode: "array" as const,
                        ...numericTicksWithInactive(spec)
                    }
                    : hasInactive && spec?.Categories
                        // Plotly orders categories by first appearance, so the inactive one is put first
                        ? {
                            categoryorder: "array" as const,
                            categoryarray: [spec.Inactive, ...spec.Categories].map(category => cleanIdentifier(category))
                        }
                        : {})
        },

        yaxis: {
            title: {
                text: sliceObjective
            }
        }
    };

    plotly.react(element, [trace], layout);
}