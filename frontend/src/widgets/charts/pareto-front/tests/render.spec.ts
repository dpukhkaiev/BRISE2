import { describe, it, expect, vi, beforeEach } from 'vitest'
import { renderParetoFront } from '@/widgets/charts/pareto-front/render'

const plotly = { react: vi.fn(), purge: vi.fn() }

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
                    'Trial 1'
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
            renderParetoFront(plotly, document.createElement('div'), reply, onlyShowParetoFront, objectiveCount)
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