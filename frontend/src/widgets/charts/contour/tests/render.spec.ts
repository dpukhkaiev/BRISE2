import { describe, it, expect, vi, beforeEach } from 'vitest'
import { renderContour } from '@/widgets/charts/contour/render'
import type { ParameterSpec } from '@/entities/experiment/model/experiment.model'
import type { PointExp } from '@/entities/main/model/plot.store'

const FREQUENCY = 'Context.SearchSpace.frequency'
const THREADS = 'Context.SearchSpace.threads'

const frequencyCategories = ['twelve_hundred_hertz', 'thirteen_hundred_hertz', 'twenty_nine_hundred_hertz', 'turbo']
    .map(name => `${FREQUENCY}.${name}`)
const threadsCategories = ['one', 'two', 'four', 'thirty_two'].map(name => `${THREADS}.${name}`)

const specsByName: Record<string, ParameterSpec> = {
    [FREQUENCY]: { Name: FREQUENCY, Type: 'OrdinalHyperparameter', Level: 0, Categories: frequencyCategories, Inactive: 'inactive' },
    [THREADS]: { Name: THREADS, Type: 'OrdinalHyperparameter', Level: 0, Categories: threadsCategories, Inactive: 'inactive' }
}

const plotly = { react: vi.fn(), purge: vi.fn() }

describe('renderContour', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('purges the plot when backend result is empty', () => {
        const element = document.createElement('div')

        renderContour(plotly, element, {}, specsByName, [], null)

        expect(plotly.purge).toHaveBeenCalledWith(element)
        expect(plotly.react).not.toHaveBeenCalled()
    })

    it('renders the correct labels and values', () => {
        const element = document.createElement('div')

        renderContour(plotly, element,
            {
                contour: {
                    x: [50, 60],
                    y: [4, 8],
                    z: [
                        [1, 2],
                        [3, 4]
                    ],
                    x_name: FREQUENCY,
                    y_name: THREADS,
                    objective_name: 'runtime',
                    measured_cells: []
                }
            },
            specsByName,
            [],
            null
        )

        expect(plotly.react).toHaveBeenCalledTimes(1)

        const call = plotly.react.mock.calls[0]

        const passedElement = call[0]
        const data = call[1] as any

        expect(passedElement).toBe(element)

        expect(data[0]).toEqual(
            expect.objectContaining({
                type: 'contour',
                x: [50, 60],
                y: [4, 8],
                colorscale: 'Portland',
                contours: {
                    coloring: 'heatmap',
                    showlabels: false
                },
                colorbar: {
                    title: {
                        text: 'runtime'
                    }
                }
            })
        )

        expect(data[0].z).toEqual(expect.any(Array))
    })

    it('sets the correct layout', () => {
        const element = document.createElement('div')

        renderContour(plotly, element,
            {
                contour: {
                    x: [50, 60],
                    y: [4, 8],
                    z: [
                        [1, 2],
                        [3, 4]
                    ],
                    x_name: FREQUENCY,
                    y_name: THREADS,
                    objective_name: 'runtime',
                    measured_cells: []
                }
            },
            specsByName,
            [],
            null
        )

        const call = plotly.react.mock.calls[0]
        const layout = call[2] as any

        expect(layout.xaxis).toEqual({
            tickvals: frequencyCategories.map((_, index) => index),
            ticktext: ['twelve_hundred_hertz', 'thirteen_hundred_hertz', 'twenty_nine_hundred_hertz', 'turbo'],
            title: {
                text: 'frequency'
            }
        })

        expect(layout.yaxis).toEqual({
            tickvals: threadsCategories.map((_, index) => index),
            ticktext: ['one', 'two', 'four', 'thirty_two'],
            title: {
                text: 'threads'
            }
        })
    })

    it('names the ticks of a nominal parameter by the own names of its categories', () => {
        const nominalSpecs: Record<string, ParameterSpec> = {
            [FREQUENCY]: { ...specsByName[FREQUENCY], Type: 'NominalHyperparameter' },
            [THREADS]: { ...specsByName[THREADS], Type: 'NominalHyperparameter' }
        }

        renderContour(plotly, document.createElement('div'),
            {
                contour: {
                    x: [0, 1, 2, 3],
                    y: [0, 1, 2, 3],
                    z: [[1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4]],
                    x_name: FREQUENCY,
                    y_name: THREADS,
                    objective_name: 'runtime',
                    measured_cells: []
                }
            },
            nominalSpecs,
            [],
            null
        )

        const layout = plotly.react.mock.calls[0][2] as any
        expect(layout.xaxis.ticktext).toEqual(['twelve_hundred_hertz', 'thirteen_hundred_hertz', 'twenty_nine_hundred_hertz', 'turbo'])
        expect(layout.yaxis.ticktext).toEqual(['one', 'two', 'four', 'thirty_two'])
    })

    describe('the measured cells', () => {
        const BETA = 'Context.SearchSpace.beta'

        const configuration = (frequency: string, threads: string, beta: number, runtime: number): PointExp => ({
            parameters: { [FREQUENCY]: `${FREQUENCY}.${frequency}`, [THREADS]: `${THREADS}.${threads}`, [BETA]: beta },
            results: { runtime, energy: runtime * 10 },
            time: '1m 0s',
            'measured points': 1
        })

        // the first two configurations share a cell, as they differ only in beta, which is on neither axis
        const configurations = [
            configuration('twelve_hundred_hertz', 'two', 1, 1),
            configuration('twelve_hundred_hertz', 'two', 5, 3),
            configuration('twenty_nine_hundred_hertz', 'thirty_two', 1, 10)
        ]

        // a contour of the two ordinal parameters: a position is the index of a category
        const contour = (measuredCells: object[], extra: object = {}) => ({
            contour: {
                x: [0, 1, 2, 3],
                y: [0, 1, 2, 3],
                z: [[0, 0, 0, 0], [2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 10, 0]],
                x_name: FREQUENCY,
                y_name: THREADS,
                x_categories: frequencyCategories,
                y_categories: threadsCategories,
                objective_name: 'runtime',
                measured_cells: measuredCells,
                ...extra
            }
        })
        const cells = [
            { x: 0, y: 1, mean: 2, trials: [0, 1] },
            { x: 2, y: 3, mean: 10, trials: [2] }
        ]

        const draw = (result: object, solution: PointExp | null = null) => {
            renderContour(plotly, document.createElement('div'), result as any, specsByName, configurations, solution)
            const [, data, layout] = plotly.react.mock.calls.at(-1)!
            return { surface: data[0], markers: data[1], star: data[2], layout }
        }

        const hoverLines = (markers: any, cell: number): string[] => markers.customdata[cell].split('<br>')

        it('marks each measured cell by a cross at its position', () => {
            const { markers } = draw(contour(cells))

            expect(markers.mode).toBe('markers')
            expect(markers.marker.symbol).toBe('cross')
            expect(markers.x).toEqual([0, 2])
            expect(markers.y).toEqual([1, 3])
        })

        it('tells in the hover of a cell its parameters, its mean and its configurations with their results', () => {
            const { markers } = draw(contour(cells))

            expect(hoverLines(markers, 0)).toEqual([
                'frequency: twelve_hundred_hertz',
                'threads: two',
                'runtime (mean): 2',
                '2 configurations',
                'frequency=twelve_hundred_hertz, threads=two, beta=1: 1',
                'frequency=twelve_hundred_hertz, threads=two, beta=5: 3'
            ])
            expect(hoverLines(markers, 1)).toEqual([
                'frequency: twenty_nine_hundred_hertz',
                'threads: thirty_two',
                'runtime (mean): 10',
                '1 configuration',
                'frequency=twenty_nine_hundred_hertz, threads=thirty_two, beta=1: 10'
            ])
        })

        it('lists in the hover the result of the objective of the contour', () => {
            const energyCells = cells.map(cell => ({ ...cell, mean: cell.mean * 10 }))
            const { markers } = draw(contour(energyCells, { objective_name: 'energy' }))

            expect(hoverLines(markers, 0).slice(2, 3)).toEqual(['energy (mean): 20'])
            expect(hoverLines(markers, 0).slice(4)).toEqual([
                'frequency=twelve_hundred_hertz, threads=two, beta=1: 10',
                'frequency=twelve_hundred_hertz, threads=two, beta=5: 30'
            ])
        })

        it('rounds a numeric value and the mean in the hover to four significant digits', () => {
            // the configuration has alpha, as every configuration of an alpha x threads contour does
            const withAlpha: PointExp = {
                parameters: { 'Context.SearchSpace.alpha': 0.12, [THREADS]: `${THREADS}.two` },
                results: { runtime: 2.123456 },
                time: '1m 0s',
                'measured points': 1
            }
            renderContour(plotly, document.createElement('div'), {
                contour: {
                    x: [0.123456, 0.5, 0.9],
                    y: [0, 1, 2, 3],
                    z: [[1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1]],
                    x_name: 'Context.SearchSpace.alpha',
                    y_name: THREADS,
                    y_categories: threadsCategories,
                    objective_name: 'runtime',
                    measured_cells: [{ x: 0.123456, y: 1, mean: 2.123456, trials: [0] }]
                }
            }, specsByName, [withAlpha], null)
            const markers = plotly.react.mock.calls.at(-1)![1][1]

            expect(hoverLines(markers, 0).slice(0, 3)).toEqual(['alpha: 0.1235', 'threads: two', 'runtime (mean): 2.123'])
        })

        it('shows no name of a trace in the hover of a marker', () => {
            const { markers } = draw(contour(cells))

            expect(markers.hovertemplate).toBe('%{customdata}<extra></extra>')
        })

        it('takes no hover for the surface and the star, so that a marker beneath answers', () => {
            const { surface, markers, star } = draw(contour(cells), configurations[2])

            expect(surface.hoverinfo).toBe('skip')
            expect(star.hoverinfo).toBe('skip')
            expect(['skip', 'none']).not.toContain(markers.hoverinfo)
        })

        it('marks the solution by a star on the marker of its cell', () => {
            const { star } = draw(contour(cells), configurations[2])

            expect(star.marker.symbol).toBe('star')
            expect(star.x).toEqual([2])
            expect(star.y).toEqual([3])
        })

        it('marks the solution of a cell that holds several configurations on the marker of that cell', () => {
            const { star } = draw(contour(cells), configurations[1])

            expect(star.x).toEqual([0])
            expect(star.y).toEqual([1])
        })

        it.each([
            ['is not known yet', null],
            ['is not among the configurations of the contour', configuration('turbo', 'one', 1, 4)]
        ])('draws no star while the solution %s', (_, solution) => {
            const { star } = draw(contour(cells), solution)

            expect(star.x).toEqual([])
            expect(star.y).toEqual([])
        })

        it('shows no legend', () => {
            const { layout } = draw(contour(cells))

            expect(layout.showlegend).toBe(false)
        })
    })
})
