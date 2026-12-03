import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ref } from 'vue'
import { renderSlice } from '@/widgets/charts/slice/render'
import type { PointExp } from '@/entities/main/model/plot.store'
import type { ParameterSpec } from '@/entities/experiment/model/experiment.model'

const allRes = ref<PointExp[]>([
    {
        parameters: {
            frequency: 50,
            threads: 4
        },
        results: [123.4],
        time: '1m 20s',
        'measured points': 1
    }
])

const plotly = { react: vi.fn(), purge: vi.fn() }

describe('renderSlice', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('purges the plot when allRes is empty', () => {
        const element = document.createElement('div')

        const emptyAllRes = ref<PointExp[]>([])
        renderSlice(plotly, element, emptyAllRes.value, 'frequency', 'runtime', {})

        expect(plotly.purge).toHaveBeenCalledWith(element)
        expect(plotly.react).not.toHaveBeenCalled()
    })

    it('renders the correct labels and values', () => {
        const element = document.createElement('div')

        const testData: PointExp[] = [
            {
                parameters: {
                    frequency: 50
                },
                results: {
                    runtime: 30
                },
                time: '1m 0s',
                'measured points': 1
            },
            {
                parameters: {
                    frequency: 60
                },
                results: {
                    runtime: 10
                },
                time: '2m 0s',
                'measured points': 2
            },
            {
                parameters: {
                    frequency: 70
                },
                results: {
                    runtime: 20
                },
                time: '3m 0s',
                'measured points': 3
            }
        ]

        renderSlice(plotly, element, testData, 'frequency', 'runtime', {})

        expect(plotly.react).toHaveBeenCalledTimes(1)

        const call = plotly.react.mock.calls[0]

        const passedElement = call[0]
        const data = call[1] as any

        expect(passedElement).toBe(element)

        expect(data).toEqual([
            {
                type: "scatter",
                mode: "markers",

                x: [50, 60, 70],

                y: [30, 10, 20],

                text: [
                    'Configuration 1',
                    'Configuration 2',
                    'Configuration 3'
                ],

                hovertemplate:
                    '%{text}<br>' +
                    `frequency: %{customdata}<br>` +
                    `runtime: %{y}<extra></extra>`,

                customdata: [50, 60, 70],

                marker: {
                    size: 8,
                    color: [1, 2, 3],
                    colorscale: "Portland",
                    showscale: true,
                    colorbar: {
                        title: {
                            text: "Configuration"
                        }
                    }
                },

                showlegend: false
            }
        ])
    })

    it('sets the correct layout', () => {
        const element = document.createElement('div')

        renderSlice(plotly, element, allRes.value, 'frequency', 'runtime', {})

        const call = plotly.react.mock.calls[0]
        const layout = call[2] as any

        expect(layout).toEqual(
            {
                title: {
                    text: "Slice Plot"
                },
                autosize: true,
                hovermode: "closest",

                xaxis: {
                    title: {
                        text: 'frequency'
                    }
                },

                yaxis: {
                    title: {
                        text: 'runtime'
                    }
                }
            } 
        )
    })

    it('orders a nested ordinal parameter by its categories', () => {
        const element = document.createElement('div')
        const level = 'Context.SearchSpace.Algorithm.A.level'
        const specsByName: Record<string, ParameterSpec> = {
            [level]: {
                Name: level,
                Type: 'OrdinalHyperparameter',
                Level: 1,
                Categories: [`${level}.low`, `${level}.high`],
                Inactive: 'inactive'
            }
        }
        const configurations: PointExp[] = [
            { parameters: { [level]: `${level}.high` }, results: { runtime: 10 }, time: '1m 0s', 'measured points': 1 },
            { parameters: { [level]: `${level}.low` }, results: { runtime: 20 }, time: '2m 0s', 'measured points': 2 }
        ]

        renderSlice(plotly, element, configurations, level, 'runtime', specsByName)

        const [, data, layout] = plotly.react.mock.calls[0]
        expect(data[0].x).toEqual([1, 0])
        expect(layout.xaxis.tickvals).toEqual([0, 1])
        expect(layout.xaxis.ticktext).toEqual(['low', 'high'])
    })

    it('names and colours each point by the sequence number of its configuration', () => {
        const configurations: PointExp[] = [4, 7].map(sequence => ({
            parameters: { frequency: 50 },
            results: { runtime: 10 },
            time: '1m 0s',
            'measured points': sequence
        }))

        renderSlice(plotly, document.createElement('div'), configurations, 'frequency', 'runtime', {})

        const trace = plotly.react.mock.calls[0][1][0]
        expect(trace.text).toEqual(['Configuration 4', 'Configuration 7'])
        expect(trace.marker.color).toEqual([4, 7])
        expect(trace.hovertemplate.startsWith('%{text}<br>')).toBe(true)
    })

    it('keeps the underscores of a category on its tick', () => {
        const level = 'Context.SearchSpace.Algorithm.A.level'
        const spec: ParameterSpec = {
            Name: level, Type: 'OrdinalHyperparameter', Level: 1, Categories: [`${level}.very_low`, `${level}.very_high`], Inactive: 'inactive'
        }
        const configurations: PointExp[] = [
            { parameters: { [level]: `${level}.very_low` }, results: { runtime: 10 }, time: '1m 0s', 'measured points': 1 }
        ]

        renderSlice(plotly, document.createElement('div'), configurations, level, 'runtime', { [level]: spec })

        expect(plotly.react.mock.calls[0][2].xaxis.ticktext).toEqual(['very_low', 'very_high'])
    })

    describe('a configuration in which the parameter is inactive', () => {
        const configuration = (parameters: Record<string, unknown>, runtime: number): PointExp =>
            ({ parameters, results: { runtime }, time: '1m 0s', 'measured points': 1 })

        const level = 'Context.SearchSpace.Algorithm.A.level'
        const ordinal: ParameterSpec = {
            Name: level, Type: 'OrdinalHyperparameter', Level: 1, Categories: [`${level}.low`, `${level}.high`], Inactive: 'inactive'
        }
        const nominal: ParameterSpec = { ...ordinal, Type: 'NominalHyperparameter' }
        const numeric: ParameterSpec = { Name: level, Type: 'FloatHyperparameter', Level: 1, Lower: 0, Upper: 10, Inactive: -10 }

        const render = (spec: ParameterSpec, configurations: PointExp[]) => {
            renderSlice(plotly, document.createElement('div'), configurations, level, 'runtime', { [level]: spec })
            const [, data, layout] = plotly.react.mock.calls[0]
            return { trace: data[0], xaxis: layout.xaxis }
        }

        it('is drawn at the position next to the first category of an ordinal parameter', () => {
            const { trace, xaxis } = render(ordinal, [configuration({ [level]: `${level}.high` }, 10), configuration({}, 20)])

            expect(trace.x).toEqual([1, -1])
            expect(xaxis.tickvals).toEqual([-1, 0, 1])
            expect(xaxis.ticktext).toEqual(['inactive', 'low', 'high'])
            expect(trace.customdata).toEqual(['high', 'inactive'])
        })

        it('is drawn at the inactive category of a nominal parameter', () => {
            const { trace } = render(nominal, [configuration({ [level]: `${level}.high` }, 10), configuration({}, 20)])

            expect(trace.x).toEqual(['high', 'inactive'])
        })

        it.each([
            ['after', [configuration({ [level]: `${level}.high` }, 10), configuration({}, 20)]],
            ['before', [configuration({}, 20), configuration({ [level]: `${level}.high` }, 10)]]
        ])('is the first category of a nominal axis when its configuration comes %s the others', (_, configurations) => {
            const { xaxis } = render(nominal, configurations)

            expect(xaxis.categoryorder).toBe('array')
            expect(xaxis.categoryarray).toEqual(['inactive', 'low', 'high'])
        })

        it('leaves the order of a nominal axis to Plotly when the parameter is active in every configuration', () => {
            const { xaxis } = render(nominal, [configuration({ [level]: `${level}.high` }, 10), configuration({ [level]: `${level}.low` }, 20)])

            expect(xaxis.categoryorder).toBeUndefined()
        })

        it('is drawn below the lower bound of a numeric parameter, on a labelled tick', () => {
            const { trace, xaxis } = render(numeric, [configuration({ [level]: 4 }, 10), configuration({}, 20)])

            expect(trace.x[0]).toBe(4)
            expect(trace.x[1]).toBeLessThan(0)
            expect(xaxis.tickvals[0]).toBe(trace.x[1])
            expect(xaxis.ticktext[0]).toBe('inactive')
        })

        it('adds no inactive mark when the parameter is active in every configuration', () => {
            const configurations = [configuration({ [level]: 4 }, 10), configuration({ [level]: 5 }, 20)]

            expect(render(numeric, configurations).xaxis.ticktext).toBeUndefined()
        })
    })
})
