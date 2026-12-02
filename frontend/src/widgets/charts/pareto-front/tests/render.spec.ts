import { describe, it, expect, vi, beforeEach } from 'vitest'
import { renderParetoFront } from '@/widgets/charts/pareto-front/render'
import type { PointExp } from '@/entities/main/model/plot.store'

const plotly = { react: vi.fn(), purge: vi.fn() }

// the configurations of a request: the point of `number` n is the configuration at index n, which has its own sequence number
const configurationsOf = (...sequence: number[]): PointExp[] => sequence.map(measured => ({
    configurations: { frequency: 50, threads: 4 },
    results: { energy: 100, runtime: 150 },
    time: '1m 0s',
    'measured points': measured
}))

describe('renderParetoFront', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('purges the plot when objectives are empty', () => {
        const element = document.createElement('div')

        renderParetoFront(plotly, element, {
            "objective_names": [],
            "all_points": [
                {
                    'energy': 100,
                    'runtime': 150
                },
                {
                    'energy': 120,
                    'runtime': 160
                }
            ],
            "pareto_points": [
                {
                    'energy': 100,
                    'runtime': 150
                }
            ]
        },
        [],
        false,
        2
    )

        expect(plotly.purge).toHaveBeenCalledWith(element)
        expect(plotly.react).not.toHaveBeenCalled()
    })

    it('renders the correct labels and values', () => {
        const element = document.createElement('div')

        renderParetoFront(plotly, element, {
            "objective_names": ['energy', 'runtime'],
            "all_points": [
                {
                    'x': 100,
                    'y': 150,
                    'number': 1
                },
                {
                    'x': 120,
                    'y': 160,
                    'number': 2
                }
            ],
            "pareto_points": [
                {
                    'x': 100,
                    'y': 150,
                    'number': 1
                }
            ]},
            configurationsOf(1, 2, 3),
            true,
            2
        )

        expect(plotly.react).toHaveBeenCalledTimes(1)

        const call = plotly.react.mock.calls[0]

        const passedElement = call[0]
        const data = call[1] as any

        expect(passedElement).toBe(element)

        expect(data).toEqual([
            {
                x: [100],
                y: [150],
                mode: "markers" as const,
                type: "scatter" as const,
                name: "Pareto front",
                marker: {
                    size: 10,
                    color: "red",
                    symbol: "diamond"
                },
                text: [
                    'Configuration 2'
                ],
                hovertemplate:
                    "%{text}<br>" +
                    'energy' +
                    ": %{x}<br>" +
                    'runtime' +
                    ": %{y}<extra></extra>"
            }
        ])
    })

    it('sets the correct layout', () => {
        const element = document.createElement('div')

        renderParetoFront(plotly, element, {
            "objective_names": ['energy', 'runtime'],
            "all_points": [
                {
                    'x': 100,
                    'y': 150,
                    'number': 1
                },
                {
                    'x': 120,
                    'y': 160,
                    'number': 2
                }
            ],
            "pareto_points": [
                {
                    'x': 100,
                    'y': 150,
                    'number': 1
                }
            ]},
            configurationsOf(1, 2, 3),
            true,
            2
        )

        const call = plotly.react.mock.calls[0]
        const layout = call[2] as any

        expect(layout).toEqual({
            autosize: true,
            title: {
                text: "Pareto Front"
            },
            xaxis: {
                title: {
                    text: 'energy'
                }
            },
            yaxis: {
                title: {
                    text: 'runtime'
                }
            },
            hovermode: "closest" as const,
            showlegend: true
        })
    })

    it('names each point by the sequence number of its configuration', () => {
        renderParetoFront(plotly, document.createElement('div'), {
            "objective_names": ['energy', 'runtime'],
            "all_points": [
                { 'x': 100, 'y': 150, 'number': 0 },
                { 'x': 120, 'y': 160, 'number': 1 }
            ],
            "pareto_points": [
                { 'x': 120, 'y': 160, 'number': 1 }
            ]
        }, configurationsOf(5, 9), false, 2)

        const data = plotly.react.mock.calls[0][1] as any[]
        expect(data[0].text).toEqual(['Configuration 5', 'Configuration 9'])
        expect(data[1].text).toEqual(['Configuration 9'])
        expect(data[0].hovertemplate.startsWith('%{text}<br>')).toBe(true)
        expect(data[1].hovertemplate.startsWith('%{text}<br>')).toBe(true)
    })

    describe('the legend entry of the front', () => {
        const reply = {
            "objective_names": ['energy', 'runtime'],
            "all_points": [
                { 'x': 100, 'y': 150, 'number': 1 },
                { 'x': 120, 'y': 160, 'number': 2 }
            ],
            "pareto_points": [
                { 'x': 100, 'y': 150, 'number': 1 }
            ]
        }

        const draw = (objectiveCount: number, onlyShowParetoFront: boolean) => {
            renderParetoFront(plotly, document.createElement('div'), reply, configurationsOf(1, 2, 3), onlyShowParetoFront, objectiveCount)
            const [, data, layout] = plotly.react.mock.calls[0]
            return { data: data as any[], layout: layout as any }
        }

        it.each([3, 4])('counts the objectives of the front in its legend entry when there are three or more (%i)', (count) => {
            const { data } = draw(count, false)

            expect(data[1].name).toBe(`Pareto front (all ${count} objectives)`)
        })

        it('names the front plainly with two objectives', () => {
            const { data } = draw(2, false)

            expect(data[1].name).toBe('Pareto front')
        })

        it('shows the legend when it draws the front alone', () => {
            const { data, layout } = draw(4, true)

            expect(data).toHaveLength(1)
            expect(data[0].name).toBe('Pareto front (all 4 objectives)')
            expect(layout.showlegend).toBe(true)
        })
    })
})