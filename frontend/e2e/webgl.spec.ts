import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { collectPageErrors, readFixture, runExperiment, sendNewEvent, uploadExperiment } from './support/experiment'
import { configurationsOfRegion } from '@/entities/experiment/lib/regions'
import { IN_VIEW_MARGIN_PX } from '@/widgets/charts/model/use-chart-render'

// A panel is in range this far above and below the viewport (the app's margin). A panel is asserted out of range only
// beyond twice that, so that a panel on the edge is not asserted either way.
const OUT_OF_RANGE_PX = 2 * IN_VIEW_MARGIN_PX

// the page's record of the WebGL contexts (window.__gl), set by the init script
interface GlRecord { alive: Set<HTMLCanvasElement>, created: number, max: number }
type GlWindow = typeof window & { __gl: GlRecord }
// the graph div of a drawn Parallel Coordinates panel holds the traces it was given: a value per configuration of its
// region in each dimension
type ParcoordsDiv = HTMLElement & { data?: { dimensions?: { values: unknown[] }[] }[] }

// Records the page's WebGL contexts in `window.__gl` from now on. Call it before the page opens. A context is alive until
// it is lost (a removed canvas whose context was not released stays in the set, as the browser counts it until it is
// collected).
async function recordGlContexts(page: Page): Promise<void> {
    await page.addInitScript(() => {
        const gl: GlRecord = { alive: new Set(), created: 0, max: 0 };
        (window as GlWindow).__gl = gl
        const getContext = HTMLCanvasElement.prototype.getContext
        const counted = new WeakSet<HTMLCanvasElement>()
        HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...rest: unknown[]) {
            const context: unknown = Reflect.apply(getContext, this, [type, ...rest])
            if (context && /webgl/.test(type) && !counted.has(this)) {
                counted.add(this)
                gl.created++
                gl.alive.add(this)
                gl.max = Math.max(gl.max, gl.alive.size)
                this.addEventListener('webglcontextlost', () => gl.alive.delete(this))
            }
            return context
        } as typeof HTMLCanvasElement.prototype.getContext
    })
}

// the live contexts of canvases that are no longer in the page: a leak of any size, whatever the browser's limit
const leakedContexts = (page: Page) => page.evaluate(() => [...(window as GlWindow).__gl.alive].filter(canvas => !canvas.isConnected).length)

test('Parallel Coordinates panels draw in view and draw a new event, are released out of range and stay under the context limit', async ({ page }) => {
    test.setTimeout(120_000)

    await recordGlContexts(page)
    const errors = collectPageErrors(page)
    const warnings: string[] = []
    page.on('console', message => {
        if (/Too many active WebGL contexts/.test(message.text())) warnings.push(message.text())
    })

    const backend = await FakeBackend.attach(page)
    const fixture = readFixture('hh_experiment')
    // the last event comes once the panels have drawn the others: a live update of a panel in view
    await runExperiment(page, backend, fixture, ['ParallelCoordinates'], { holdLastEvent: true })

    const panels = page.locator('.chart-block--parallel').getByTestId('region-plot')
    await expect(panels).toHaveCount(fixture.description_event.regions.length)

    // per panel: where it is and what it drew (a non-pick WebGL canvas that is not blank has lines). Only a panel in
    // view is read back: a readback is slow in a software renderer, and the other panels are judged by their canvases.
    const readPanels = () => panels.evaluateAll((elements, outOfRange) => elements.map((element, index) => {
        const rect = element.getBoundingClientRect()
        const inView = rect.bottom > 0 && rect.top < window.innerHeight
        const drawn = inView && [...element.querySelectorAll<HTMLCanvasElement>('canvas.gl-canvas')]
            .filter(canvas => !canvas.className.includes('pick'))
            .some(canvas => {
                const blank = document.createElement('canvas')
                blank.width = canvas.width
                blank.height = canvas.height
                return canvas.width > 0 && canvas.toDataURL() !== blank.toDataURL()
            })
        return {
            index,
            inView,
            outOfRange: rect.bottom < -outOfRange || rect.top > window.innerHeight + outOfRange,
            canvases: element.querySelectorAll('canvas.gl-canvas').length,
            drawn
        }
    }), OUT_OF_RANGE_PX)
    // what is wrong now: a panel in view has no lines, a panel out of range still holds canvases, a removed canvas
    // still holds a context
    const problems = async () => {
        const leaked = await leakedContexts(page)
        return [
            ...(await readPanels()).flatMap(panel => [
                ...(panel.inView && !panel.drawn ? [`panel ${panel.index} is in view and has no lines`] : []),
                ...(panel.outOfRange && panel.canvases > 0 ? [`panel ${panel.index} is out of range and still holds ${panel.canvases} canvases`] : [])
            ]),
            ...(leaked > 0 ? [`${leaked} removed canvases still hold a WebGL context`] : [])
        ]
    }

    // down through every panel, then back to the first: a released panel draws again when it is back in view
    const regionCount = fixture.description_event.regions.length
    const stops = [...Array.from({ length: regionCount }, (_, index) => index), 0]
    for (const [step, index] of stops.entries()) {
        await panels.nth(index).scrollIntoViewIfNeeded()
        const where = step < regionCount ? `scrolling down to panel ${index}` : `scrolling back to panel ${index}`
        await expect.poll(problems, { message: `after ${where}`, timeout: 20_000 }).toEqual([])
    }

    // the loop ends with panel 0, the root's, in view and drawn: the held-back event reaches it (every configuration
    // does), and the panel draws it
    const sent = fixture.new_events.slice(0, -1).flat()
    const heldBack = fixture.new_events[fixture.new_events.length - 1]
    const root = fixture.description_event.regions[0]
    expect(configurationsOfRegion(heldBack, root).length, 'the held-back event reaches the root region').toBeGreaterThan(0)
    // the distinct numbers of values of the panel's dimensions: all the same, or none if it holds no data
    const valuesPerDimension = () => panels.nth(0).evaluate(element =>
        [...new Set(((element as ParcoordsDiv).data?.[0]?.dimensions ?? []).map(dimension => dimension.values.length))])
    await expect.poll(valuesPerDimension, { message: 'values per dimension before the event' })
        .toEqual([configurationsOfRegion(sent, root).length])
    sendNewEvent(backend, heldBack)
    await expect.poll(valuesPerDimension, { message: 'values per dimension after the event' })
        .toEqual([configurationsOfRegion([...sent, ...heldBack], root).length])

    // Chrome's own signal that its limit of live contexts was exceeded, whatever the limit is: it never appeared
    const { created, max, alive } = await page.evaluate(() => {
        const gl = (window as GlWindow).__gl
        return { created: gl.created, max: gl.max, alive: gl.alive.size }
    })
    console.log(`WebGL contexts: ${created} created, at most ${max} alive at once, ${alive} alive now`)
    expect(created, 'the panels created contexts at all').toBeGreaterThan(0)
    expect(warnings, 'Chrome warnings about too many contexts').toEqual([])
    expect(errors, 'console and page errors').toEqual([])
})

test('a new upload releases the WebGL contexts of the charts it removes', async ({ page }) => {
    test.setTimeout(120_000)

    // tall enough for the first Parallel Coordinates panel (its top is at about 1100 px with the page at the top) to be
    // in range next to the Upload button, so it is drawn when the upload removes it
    await page.setViewportSize({ width: 1280, height: 1400 })
    await recordGlContexts(page)
    const errors = collectPageErrors(page)

    const backend = await FakeBackend.attach(page)
    const fixture = readFixture('hh_experiment')
    await runExperiment(page, backend, fixture, ['OptimizationHistory', 'ParallelCoordinates'])

    // the upload removes drawn charts: both hold live contexts on canvases of the page
    const liveContexts = (selector: string) => page.evaluate(
        selector => [...(window as GlWindow).__gl.alive].filter(canvas => canvas.isConnected && canvas.closest(selector)).length,
        selector)
    await expect.poll(() => liveContexts('.chart-block--opt-hist'), { message: 'contexts of Optimization History' }).toBeGreaterThan(0)
    await expect.poll(() => liveContexts('.chart-block--parallel [data-testid=region-plot]'), { message: 'contexts of Parallel Coordinates' }).toBeGreaterThan(0)

    await page.getByRole('button', { name: 'Stop' }).click()
    await uploadExperiment(page, fixture)

    await expect(page.locator('.chart-block'), 'the upload removes the charts').toHaveCount(0)
    await expect.poll(() => leakedContexts(page), { message: 'removed canvases that still hold a WebGL context' }).toBe(0)
    expect(errors, 'console and page errors').toEqual([])
})
