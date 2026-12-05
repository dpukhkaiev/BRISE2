import { mount, enableAutoUnmount } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { settle } from '@/widgets/charts/tests/support/chartTiming'
import { createPinia, setActivePinia } from 'pinia'
import { ref, shallowRef } from 'vue'
import { Contour } from '@/widgets/charts/contour'
import { specsByName as fixtureSpecsByName } from '@/widgets/charts/tests/support/searchSpaceFixture'

const result = {
    contour: {
        x: [50, 60],
        y: [4, 8],
        z: expect.any(Array),
        x_name: 'frequency',
        y_name: 'threads',
        objective_name: 'runtime',
        measured_cells: []
    }
}

const { calculatePlotMock } = vi.hoisted(() => ({
    calculatePlotMock: vi.fn()
}))

const { renderContourMock } = vi.hoisted(() => ({
    renderContourMock: vi.fn()
}))

// as the plot store declares them: the points of allRes are plain objects, while solution is a deep ref
const allRes = shallowRef<any[]>([])
const solution = ref<any>(null)

// a configuration with both parameters of the plot; the plot service needs two of them
const configuration = (frequency: number, threads: number) => ({ parameters: { frequency, threads }, results: { runtime: 100 } })

const specsByName = ref(fixtureSpecsByName)

const plotlyInstance = ref({ react: vi.fn(), purge: vi.fn() })

vi.mock('@/entities/main/model/plot.store', () => ({
    usePlotStore: vi.fn(() => ({
        allRes,
        solution
    }))
}))

vi.mock('@/entities/main', () => ({
    useMainEventStore: vi.fn(() => ({
        specsByName,
        plotlyInstance
    }))
}))

vi.mock('@/entities/main/api/main.client.store', () => ({
    MainClientApi: {
        calculatePlot: calculatePlotMock
    }
}))

vi.mock('@/widgets/charts/contour/render', () => ({
    renderContour: renderContourMock
}))



// every mounted chart watches the module-level refs below until it is unmounted; a leftover one would draw with
// its old props when a later test changes them
enableAutoUnmount(afterEach)

describe('Contour Plot', () => {
    beforeEach(() => {
        vi.useFakeTimers()
        setActivePinia(createPinia())

        vi.clearAllMocks()

        allRes.value = []
        solution.value = null
    })

    afterEach(() => {
        vi.useRealTimers()
    })

    // the configurations and the solution of the last call of renderContour(plotly, element, result, specsByName, configurations, solution)
    const lastDrawn = () => {
        const [, , , , configurations, drawnSolution] = renderContourMock.mock.lastCall!
        return { configurations, solution: drawnSolution }
    }

    const mountComponent = (extraProps: { active?: boolean } = {}) => {
        return mount(Contour, {
            props: {
                contourParam1: 'frequency',
                contourParam2: 'threads',
                contourObjective: 'runtime',
                ...extraProps
            },
            global: {
                plugins: [createPinia()]
            }
        })
    }

    it('calls backend with the correct parameters and objective when allRes changes', async () => {
        mountComponent()

        await settle()

        allRes.value = [
            {
                parameters: {
                    frequency: 50,
                    threads: 4
                },
                results: [123.4],
                time: '10m 20s',
                'measured points': 1
            },
            {
                parameters: {
                    frequency: 60,
                    threads: 8
                },
                results: [125.4],
                time: '10m 20s',
                'measured points': 1
            }
        ]

        await settle()

        expect(calculatePlotMock).toHaveBeenCalled()

        expect(calculatePlotMock).toHaveBeenLastCalledWith(
            "contour",
            {
                "trials": allRes.value,
                "param1": 'frequency',
                "param2": 'threads',
                "objective": 'runtime'
            }
        )
    })

    it('passes result from backend to render', async () => {

        calculatePlotMock.mockResolvedValue(result)

        const wrapper = mountComponent()

        await settle()

        allRes.value = [configuration(50, 4), configuration(60, 8)]

        await settle()

        expect(renderContourMock).toHaveBeenCalledWith(
            plotlyInstance.value,
            wrapper.find('div').element,
            result,
            specsByName.value,
            allRes.value,
            null
        )
    })

    it('draws with the configurations that it sent to the plot service', async () => {
        calculatePlotMock.mockResolvedValue(result)
        mountComponent()
        await settle()

        const active = [configuration(60, 8), configuration(50, 4)]
        allRes.value = [active[0], { parameters: { frequency: 50 }, results: { runtime: 90 } }, active[1]]
        await settle()

        expect(lastDrawn().configurations).toEqual(active)
        // the same array: a cell's configurations are indices into the list that was sent
        expect(lastDrawn().configurations).toBe(calculatePlotMock.mock.lastCall?.[1].trials)
    })

    it('draws with a solution that is found among its configurations', async () => {
        calculatePlotMock.mockResolvedValue(result)
        mountComponent()
        await settle()

        allRes.value = [configuration(50, 4), configuration(60, 8)]
        solution.value = allRes.value[1]
        await settle()

        const { configurations, solution: drawnSolution } = lastDrawn()
        expect(configurations.indexOf(drawnSolution)).toBe(1)
    })

    it('draws again with a new plot request when the solution arrives', async () => {
        calculatePlotMock.mockResolvedValue(result)
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        mountComponent()
        await settle()
        const requests = calculatePlotMock.mock.calls.length
        const drawings = renderContourMock.mock.calls.length

        solution.value = allRes.value[1]
        await settle()

        expect(calculatePlotMock).toHaveBeenCalledTimes(requests + 1)
        expect(renderContourMock).toHaveBeenCalledTimes(drawings + 1)
    })

    it('draws nothing while inactive, and once with the latest data when it turns active', async () => {
        const wrapper = mountComponent({ active: false })
        await settle()
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        await settle()
        expect(calculatePlotMock).not.toHaveBeenCalled()
        expect(renderContourMock).not.toHaveBeenCalled()

        await wrapper.setProps({ active: true })
        await settle()

        expect(calculatePlotMock).toHaveBeenCalledTimes(1)
        expect(renderContourMock).toHaveBeenCalledTimes(1)
        expect(calculatePlotMock.mock.calls[0][1].trials).toHaveLength(2)
    })

    it('rerenders when allRes changes', async () => {
        allRes.value = [configuration(50, 4)]
        mountComponent()

        await settle()
        const callsBeforeChange = calculatePlotMock.mock.calls.length

        // the second configuration: the plot service needs two
        allRes.value = [...allRes.value, configuration(60, 8)]

        await settle()

        expect(calculatePlotMock.mock.calls.length)
            .toBeGreaterThan(callsBeforeChange)
    })

    it('rerenders when contourParam1 changes', async () => {
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        const wrapper = mountComponent()

        await settle()

        const callsBeforeChange = calculatePlotMock.mock.calls.length

        await wrapper.setProps({
            contourParam1: 'threads'
        })

        await settle()

        expect(calculatePlotMock.mock.calls.length)
            .toBeGreaterThan(callsBeforeChange)

        expect(calculatePlotMock).toHaveBeenLastCalledWith(
            "contour",
            {
                "trials": allRes.value,
                "param1": 'threads',
                "param2": 'threads',
                "objective": 'runtime'
            }
        )
    })

    it('rerenders when contourParam2 changes', async () => {
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        const wrapper = mountComponent()

        await settle()

        const callsBeforeChange = calculatePlotMock.mock.calls.length

        await wrapper.setProps({
            contourParam2: 'frequency'
        })

        await settle()

        expect(calculatePlotMock.mock.calls.length)
            .toBeGreaterThan(callsBeforeChange)

        expect(calculatePlotMock).toHaveBeenLastCalledWith(
            "contour",
            {
                "trials": allRes.value,
                "param1": 'frequency',
                "param2": 'frequency',
                "objective": 'runtime'
            }
        )
    })

    it('rerenders when contourObjective changes', async () => {
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        const wrapper = mountComponent()

        await settle()

        const callsBeforeChange = calculatePlotMock.mock.calls.length

        await wrapper.setProps({
            contourObjective: 'energy'
        })

        await settle()

        expect(calculatePlotMock.mock.calls.length)
            .toBeGreaterThan(callsBeforeChange)

        expect(calculatePlotMock).toHaveBeenLastCalledWith(
            "contour",
            {
                "trials": allRes.value,
                "param1": 'frequency',
                "param2": 'threads',
                "objective": 'energy'
            }
        )
    })

    it('passes an empty result to render if result is empty', async () => {
        const emptyResult = {
            contour: {}
        }

        calculatePlotMock.mockResolvedValue(emptyResult)

        const wrapper = mountComponent()

        allRes.value = [configuration(50, 4), configuration(60, 8)]

        await settle()

        expect(renderContourMock).toHaveBeenCalledWith(
            plotlyInstance.value,
            wrapper.find('div').element,
            emptyResult,
            specsByName.value,
            allRes.value,
            null
        )
    })

    it('leaves out configurations in which a selected parameter is inactive', async () => {
        mountComponent()

        await settle()

        const active = [configuration(60, 8), configuration(50, 4)]
        const inactive = { parameters: { frequency: 50 }, results: { runtime: 90 } }
        allRes.value = [active[0], inactive, active[1]]

        await settle()

        expect(calculatePlotMock.mock.lastCall?.[1].trials).toEqual(active)
    })

    it.each([0, 1])('sends no request with %i configuration(s) that have both parameters, and gives the renderer the empty result', async (count) => {
        // a configuration without one of the parameters does not count
        allRes.value = [configuration(50, 4), configuration(60, 8)].slice(0, count).concat({ parameters: { frequency: 70 }, results: { runtime: 90 } } as any)
        const wrapper = mountComponent()

        await settle()

        expect(calculatePlotMock).not.toHaveBeenCalled()
        expect(renderContourMock).toHaveBeenLastCalledWith(plotlyInstance.value, wrapper.find('div').element, {}, specsByName.value, expect.any(Array), null)
    })

    it('draws nothing when the reply arrives after the chart stopped being shown', async () => {
        allRes.value = [configuration(50, 4), configuration(60, 8)]
        let reply: () => void = () => {}
        calculatePlotMock.mockReturnValueOnce(new Promise(resolve => { reply = () => resolve(result) }))
        const wrapper = mountComponent()
        await settle()

        await wrapper.setProps({ active: false })
        reply()
        await settle()

        expect(renderContourMock).not.toHaveBeenCalled()
    })
})
