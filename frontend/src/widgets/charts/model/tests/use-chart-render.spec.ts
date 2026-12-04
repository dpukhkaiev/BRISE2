import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { defineComponent, h, ref, shallowRef } from 'vue'
import { useChartRender } from '@/widgets/charts/model/use-chart-render'
import { resizeTo, createdResizeObservers, reportWidthOnObserve } from '@/tests/setup/resizeObserver'
import { installIntersectionObserver, uninstallIntersectionObserver, setInView, createdObservers } from '@/widgets/charts/tests/support/intersectionObserverStub'

const INTERVAL_MS = 250

// every mounted chart watches the module-level sources below until it is unmounted
enableAutoUnmount(afterEach)

type Drawing = Parameters<typeof useChartRender>[0]['render']

const plotly = shallowRef<any>(null)
const data = ref(0)
const active = ref(true)
// the value of the source each drawing saw
let seen: number[] = []

function mountChart(render: Drawing = () => { seen.push(data.value) }, options: { drawOnlyInView?: boolean } = {}) {
    const drawing = vi.fn(render)
    const Chart = defineComponent({
        setup() {
            const element = ref<HTMLElement | null>(null)
            useChartRender({
                element,
                plotly,
                sources: [data],
                render: drawing,
                active: () => active.value,
                minIntervalMs: INTERVAL_MS,
                ...options
            })
            return () => h('div', { ref: element })
        }
    })
    return { wrapper: mount(Chart), drawing }
}

// a canvas of Plotly's WebGL layers, whose context can be released with `loseContext`
function glCanvas() {
    const loseContext = vi.fn()
    const canvas = document.createElement('canvas')
    canvas.className = 'gl-canvas'
    canvas.getContext = vi.fn(() => ({ getExtension: (name: string) => name === 'WEBGL_lose_context' ? { loseContext } : null })) as any
    return { canvas, loseContext }
}

describe('useChartRender', () => {
    beforeEach(() => {
        vi.useFakeTimers()
        plotly.value = { react: vi.fn(), purge: vi.fn(), Plots: { resize: vi.fn(() => Promise.resolve()) } }
        data.value = 0
        active.value = true
        seen = []
    })

    afterEach(() => {
        vi.useRealTimers()
        vi.restoreAllMocks()
        uninstallIntersectionObserver()
    })

    it('draws once on mount when Plotly is ready, the chart is active and its element has a width', async () => {
        const { drawing } = mountChart()
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
    })

    it('draws nothing when it first turns active before its element has a width, and once with the latest data when it gets one', async () => {
        reportWidthOnObserve(false)
        active.value = false
        const { wrapper, drawing } = mountChart()
        await flushPromises()
        data.value = 1
        active.value = true
        await flushPromises()
        expect(drawing).not.toHaveBeenCalled()

        resizeTo(wrapper.element, 800)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
        expect(seen).toEqual([1])
    })

    it('draws nothing when it turns active again while its element is hidden (a width of 0), and once with the latest data when it is displayed, without a resize', async () => {
        const { wrapper, drawing } = mountChart()
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        active.value = false
        await flushPromises()
        // the browser reports no width for an element that is not displayed
        resizeTo(wrapper.element, 0)
        data.value = 1
        await flushPromises()

        active.value = true
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        // another width than its last: the drawing lays the plot out at it
        resizeTo(wrapper.element, 600)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(2)
        expect(seen).toEqual([0, 1])
        expect(plotly.value.Plots.resize).not.toHaveBeenCalled()
    })

    it('draws nothing before Plotly is ready and once when it is', async () => {
        plotly.value = null
        const { drawing } = mountChart()
        await flushPromises()
        expect(drawing).not.toHaveBeenCalled()

        plotly.value = { react: vi.fn(), purge: vi.fn() }
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
    })

    it('draws nothing while inactive, and once with the latest data when it turns active after a change', async () => {
        active.value = false
        const { drawing } = mountChart()
        await flushPromises()
        data.value = 1
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()
        expect(drawing).not.toHaveBeenCalled()

        active.value = true
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
        expect(seen).toEqual([1])
    })

    it('draws nothing when it turns active again without a change since its last drawing', async () => {
        const { drawing } = mountChart()
        await flushPromises()

        active.value = false
        await flushPromises()
        active.value = true
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
    })

    it('draws a change at once, then coalesces the changes of the interval into one drawing with the latest data', async () => {
        const { drawing } = mountChart()
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)

        data.value = 1
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(2)

        data.value = 2
        await flushPromises()
        data.value = 3
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(2)

        vi.advanceTimersByTime(INTERVAL_MS)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(3)
        expect(seen).toEqual([0, 1, 3])
    })

    it('draws nothing when its redraw falls due while it is inactive, and once with the latest data when it turns active', async () => {
        const { drawing } = mountChart()
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        data.value = 1
        await flushPromises()
        data.value = 2
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(2)

        active.value = false
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(2)

        active.value = true
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(3)
        expect(seen).toEqual([0, 1, 2])
    })

    it('starts no second drawing while one is in flight, and draws once more when it ends', async () => {
        let finish: () => void = () => {}
        const { drawing } = mountChart(() => new Promise<void>(resolve => { finish = resolve }))
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        vi.advanceTimersByTime(4 * INTERVAL_MS)
        data.value = 1
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        finish()
        await flushPromises()
        vi.advanceTimersByTime(INTERVAL_MS)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(2)
    })

    it('logs a drawing that fails, leaves the chart as it is, and draws on its next change', async () => {
        const error = new Error('drawing failed')
        const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
        let failed = false
        const { drawing } = mountChart(() => {
            if (!failed) {
                failed = true
                return Promise.reject(error)
            }
            seen.push(data.value)
        })
        await flushPromises()

        expect(logged).toHaveBeenCalledWith(error)
        expect(plotly.value.purge).not.toHaveBeenCalled()

        // no retry of its own: the chart waits for a change
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        data.value = 1
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(2)
        expect(seen).toEqual([1])
    })

    it('draws again at once, with the latest data, when a drawing fails after its data changed', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {})
        let failFirstDrawing = () => {}
        let first = true
        const { drawing } = mountChart(() => {
            if (first) {
                first = false
                return new Promise<void>((_, reject) => { failFirstDrawing = () => reject(new Error('drawing failed')) })
            }
            seen.push(data.value)
        })
        await flushPromises()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        data.value = 1
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        failFirstDrawing()
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(2)
        expect(seen).toEqual([1])
    })

    it('draws nothing after unmount, a pending drawing included, and purges its element', async () => {
        const { wrapper, drawing } = mountChart()
        await flushPromises()
        const element = wrapper.element
        data.value = 1
        await flushPromises()

        wrapper.unmount()
        vi.advanceTimersByTime(4 * INTERVAL_MS)
        await flushPromises()

        expect(drawing).toHaveBeenCalledTimes(1)
        expect(plotly.value.purge).toHaveBeenCalledWith(element)
    })

    it.each([
        { drawOnlyInView: false },
        { drawOnlyInView: true }
    ])('releases the WebGL contexts of its canvases on unmount, although the purge removes the canvases (drawOnlyInView: $drawOnlyInView)', async ({ drawOnlyInView }) => {
        installIntersectionObserver()
        const { wrapper, drawing } = mountChart(undefined, { drawOnlyInView })
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)
        const element = wrapper.element
        const first = glCanvas()
        const second = glCanvas()
        const other = document.createElement('canvas')
        other.getContext = vi.fn() as any
        element.append(first.canvas, second.canvas, other)
        // Plotly's purge removes the canvases from the element
        plotly.value.purge.mockImplementation((purged: HTMLElement) => {
            purged.querySelectorAll('.gl-canvas').forEach(canvas => canvas.remove())
        })

        wrapper.unmount()

        expect(plotly.value.purge).toHaveBeenCalledWith(element)
        expect(first.loseContext).toHaveBeenCalledTimes(1)
        expect(second.loseContext).toHaveBeenCalledTimes(1)
        expect(other.getContext).not.toHaveBeenCalled()
    })

    it('tells a drawing that resumes after unmount that it can no longer draw', async () => {
        let resume: () => void = () => {}
        let canDrawWhenResumed: boolean | undefined
        const { wrapper } = mountChart(async (canDraw) => {
            await new Promise<void>(resolve => { resume = resolve })
            canDrawWhenResumed = canDraw()
        })
        await flushPromises()

        wrapper.unmount()
        resume()
        await flushPromises()

        expect(canDrawWhenResumed).toBe(false)
    })

    it('tells a drawing that resumes after the chart stopped being shown that it can not draw, and draws once more when it is shown again', async () => {
        const canDrawWhenResumed: boolean[] = []
        let resume: () => void = () => {}
        const { drawing } = mountChart(async (canDraw) => {
            await new Promise<void>(resolve => { resume = resolve })
            canDrawWhenResumed.push(canDraw())
        })
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(1)

        active.value = false
        await flushPromises()
        resume()
        await flushPromises()
        expect(canDrawWhenResumed).toEqual([false])

        vi.advanceTimersByTime(4 * INTERVAL_MS)
        active.value = true
        await flushPromises()
        expect(drawing).toHaveBeenCalledTimes(2)
        resume()
        await flushPromises()

        expect(canDrawWhenResumed).toEqual([false, true])
    })

    describe('draw only in view', () => {
        const chartInView = (render?: Drawing) => mountChart(render, { drawOnlyInView: true })

        it('draws nothing before the chart is reported in view, and once after', async () => {
            installIntersectionObserver({ reportOnObserve: false })
            const { wrapper, drawing } = chartInView()
            await flushPromises()
            expect(drawing).not.toHaveBeenCalled()

            setInView(wrapper.element, true)
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(1)
        })

        it('releases the WebGL contexts of its canvases when it leaves the view, although the purge removes the canvases', async () => {
            installIntersectionObserver()
            const { wrapper, drawing } = chartInView()
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(1)
            const first = glCanvas()
            const second = glCanvas()
            const other = document.createElement('canvas')
            other.getContext = vi.fn() as any
            wrapper.element.append(first.canvas, second.canvas, other)
            // Plotly's purge removes the canvases from the element
            plotly.value.purge.mockImplementation((element: HTMLElement) => {
                element.querySelectorAll('.gl-canvas').forEach(canvas => canvas.remove())
            })

            setInView(wrapper.element, false)
            await flushPromises()

            expect(plotly.value.purge).toHaveBeenCalledWith(wrapper.element)
            expect(first.loseContext).toHaveBeenCalledTimes(1)
            expect(second.loseContext).toHaveBeenCalledTimes(1)
            expect(other.getContext).not.toHaveBeenCalled()
        })

        it('releases the chart when it turns inactive while in view', async () => {
            installIntersectionObserver()
            const { wrapper } = chartInView()
            await flushPromises()

            active.value = false
            await flushPromises()

            expect(plotly.value.purge).toHaveBeenCalledWith(wrapper.element)
        })

        it('does not release a chart that was never drawn: mounted off screen, then its tab is left', async () => {
            installIntersectionObserver({ reportOnObserve: false })
            const { drawing } = chartInView()
            await flushPromises()
            expect(drawing).not.toHaveBeenCalled()

            active.value = false
            await flushPromises()

            expect(plotly.value.purge).not.toHaveBeenCalled()
        })

        it('draws once with the latest data when it comes back in view, and nothing while it was out of it', async () => {
            installIntersectionObserver()
            const { wrapper, drawing } = chartInView()
            await flushPromises()
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            setInView(wrapper.element, false)
            await flushPromises()

            data.value = 1
            await flushPromises()
            data.value = 2
            await flushPromises()
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(1)

            setInView(wrapper.element, true)
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(2)
            expect(seen).toEqual([0, 2])
        })

        it('draws again when it comes back in view although its data did not change, as its drawing was purged', async () => {
            installIntersectionObserver()
            const { wrapper, drawing } = chartInView()
            await flushPromises()
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            setInView(wrapper.element, false)
            await flushPromises()

            setInView(wrapper.element, true)
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(2)
        })

        it('draws nothing when a drawing falls due after it left the view, and once with the latest data when it comes back', async () => {
            installIntersectionObserver()
            const { wrapper, drawing } = chartInView()
            await flushPromises()
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            data.value = 1
            await flushPromises()
            data.value = 2
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(2)

            setInView(wrapper.element, false)
            await flushPromises()
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(2)

            setInView(wrapper.element, true)
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(3)
            expect(seen).toEqual([0, 1, 2])
        })

        it('is not observed without the option', async () => {
            installIntersectionObserver({ reportOnObserve: false })
            const { drawing } = mountChart()
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(1)
            expect(createdObservers()).toHaveLength(0)
        })

        it('stops observing when it is unmounted', async () => {
            installIntersectionObserver()
            const { wrapper } = chartInView()
            await flushPromises()
            expect(createdObservers()).toHaveLength(1)

            wrapper.unmount()

            expect(createdObservers()[0].disconnected).toBe(true)
        })
    })

    describe('follows its width', () => {
        const resize = () => plotly.value.Plots.resize

        // a chart that has been drawn, at the width the observer reports first
        async function drawnChartOfWidth(width: number) {
            reportWidthOnObserve(false)
            const chart = mountChart()
            await flushPromises()
            resizeTo(chart.wrapper.element, width)
            await flushPromises()
            expect(chart.drawing).toHaveBeenCalledTimes(1)
            return chart
        }

        it('lays the plot out again when the width of a drawn, shown chart changes', async () => {
            const { wrapper } = await drawnChartOfWidth(800)
            expect(resize()).not.toHaveBeenCalled()

            resizeTo(wrapper.element, 600)

            expect(resize()).toHaveBeenCalledTimes(1)
            expect(resize()).toHaveBeenCalledWith(wrapper.element)
        })

        it('does nothing when the width stays, or when only the height changes', async () => {
            const { wrapper } = await drawnChartOfWidth(800)

            resizeTo(wrapper.element, 800)
            resizeTo(wrapper.element, 800, 300)

            expect(resize()).not.toHaveBeenCalled()
        })

        it('neither draws nor lays out a chart whose element is hidden (a width of 0) and displayed again at the width it had', async () => {
            const { wrapper, drawing } = await drawnChartOfWidth(800)

            resizeTo(wrapper.element, 0)
            await flushPromises()
            resizeTo(wrapper.element, 800)
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(1)
            expect(resize()).not.toHaveBeenCalled()
        })

        it('does not resize a chart that was never drawn', async () => {
            active.value = false
            const { wrapper, drawing } = mountChart()
            await flushPromises()
            expect(drawing).not.toHaveBeenCalled()

            resizeTo(wrapper.element, 800)
            resizeTo(wrapper.element, 600)

            expect(resize()).not.toHaveBeenCalled()
        })

        it('does not resize a chart while it is not shown', async () => {
            const { wrapper } = await drawnChartOfWidth(800)
            active.value = false
            await flushPromises()

            resizeTo(wrapper.element, 600)

            expect(resize()).not.toHaveBeenCalled()
        })

        it('resizes the chart once when it is shown again, if its new width was reported while it was not shown', async () => {
            const { wrapper } = await drawnChartOfWidth(800)
            active.value = false
            await flushPromises()
            resizeTo(wrapper.element, 600)
            expect(resize()).not.toHaveBeenCalled()

            active.value = true
            await flushPromises()

            expect(resize()).toHaveBeenCalledTimes(1)
        })

        it('resizes the chart once when it is shown again, if its new width is reported after it turned active again', async () => {
            const { wrapper } = await drawnChartOfWidth(800)
            active.value = false
            await flushPromises()
            // the browser reports the hidden size, then the new one once it is shown
            resizeTo(wrapper.element, 0)
            active.value = true
            await flushPromises()
            expect(resize()).not.toHaveBeenCalled()

            resizeTo(wrapper.element, 500)

            expect(resize()).toHaveBeenCalledTimes(1)
        })

        it('takes a width reported before the first drawing as the starting width', async () => {
            reportWidthOnObserve(false)
            active.value = false
            const { wrapper, drawing } = mountChart()
            await flushPromises()
            resizeTo(wrapper.element, 800)
            active.value = true
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(1)

            resizeTo(wrapper.element, 600)

            expect(resize()).toHaveBeenCalledTimes(1)
        })

        // a drawing lays the plot out at the container's width, so a resize on top of it would be redundant (that the
        // drawing ends at that width is for a browser to show, see e2e/resize.spec.ts)
        it('does not resize a chart that is redrawn when it is shown again', async () => {
            const { wrapper, drawing } = await drawnChartOfWidth(800)
            active.value = false
            await flushPromises()
            // a width change pending while it is hidden
            resizeTo(wrapper.element, 600)
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            data.value = 1
            await flushPromises()

            active.value = true
            await flushPromises()

            expect(drawing).toHaveBeenCalledTimes(2)
            expect(resize()).not.toHaveBeenCalled()
        })

        it('logs the rejection of a resize and carries on', async () => {
            const error = new Error('Resize must be passed a displayed plot div element.')
            plotly.value.Plots.resize.mockRejectedValue(error)
            const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
            const { wrapper, drawing } = await drawnChartOfWidth(800)

            resizeTo(wrapper.element, 600)
            await flushPromises()

            expect(logged).toHaveBeenCalledWith(error)
            // the chart still draws
            vi.advanceTimersByTime(4 * INTERVAL_MS)
            data.value = 1
            await flushPromises()
            expect(drawing).toHaveBeenCalledTimes(2)
        })

        it('stops observing when it is unmounted', async () => {
            const { wrapper } = await drawnChartOfWidth(800)
            expect(createdResizeObservers()).toHaveLength(1)

            wrapper.unmount()

            expect(createdResizeObservers()[0].disconnected).toBe(true)
        })
    })
})
