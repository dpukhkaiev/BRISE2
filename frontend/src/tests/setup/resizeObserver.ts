import { beforeEach } from 'vitest'

// jsdom has no ResizeObserver, and every chart creates one. This stub, installed for all specs through `setupFiles`
// (vite.config.ts), reports a size when observing starts, as the browser does for a displayed element, so a spec that
// does not care sees its chart drawn; `reportWidthOnObserve(false)` leaves it to `resizeTo`, as for an element that is not
// displayed.

// the width an element is reported at when observing starts
const INITIAL_WIDTH = 800
// Plotly's default height; the charts never read it
const HEIGHT = 450

// eslint-disable-next-line no-unused-vars -- the names document the parameters
type Callback = (entries: ResizeObserverEntry[], observer: ResizeObserver) => void

class StubResizeObserver {
    static reportOnObserve = true
    static instances: StubResizeObserver[] = []

    readonly observed = new Set<Element>()
    disconnected = false
    private readonly callback: Callback

    constructor(callback: Callback) {
        this.callback = callback
        StubResizeObserver.instances.push(this)
    }

    observe(element: Element) {
        this.observed.add(element)
        if (StubResizeObserver.reportOnObserve) {
            void Promise.resolve().then(() => {
                if (!this.disconnected && this.observed.has(element)) this.report(element, INITIAL_WIDTH, HEIGHT)
            })
        }
    }

    unobserve(element: Element) {
        this.observed.delete(element)
    }

    disconnect() {
        this.disconnected = true
        this.observed.clear()
    }

    report(element: Element, width: number, height: number) {
        const entry = { target: element, contentRect: { width, height } } as ResizeObserverEntry
        this.callback([entry], this as unknown as ResizeObserver)
    }
}

;(globalThis as any).ResizeObserver = StubResizeObserver

beforeEach(() => {
    StubResizeObserver.instances = []
    StubResizeObserver.reportOnObserve = true
})

// the class the code under test gets from `globalThis`, so these helpers and the code share one list of observers
const installed = () => (globalThis as any).ResizeObserver as typeof StubResizeObserver

// whether the observers report INITIAL_WIDTH when observing starts, in the current test
export function reportWidthOnObserve(report: boolean) {
    installed().reportOnObserve = report
}

// tells the observers of `element` its size, as the browser does when it changes (with `reportWidthOnObserve(false)`, the
// first report too)
export function resizeTo(element: Element, width: number, height = HEIGHT) {
    for (const observer of installed().instances) {
        if (observer.observed.has(element)) observer.report(element, width, height)
    }
}

// the observers created in the current test
export function createdResizeObservers() {
    return installed().instances
}
