import { test, expect } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { collectPageErrors, readFixture, runExperiment } from './support/experiment'
import type { PlotName } from './support/experiment'

// the charts that draw wherever they are on the page, one plot each in EnergyExperiment (Parallel Coordinates draws
// only near the viewport and is released while hidden, which webgl.spec.ts covers)
const SELECTION: PlotName[] = ['OptimizationHistory', 'Heatmap', 'RankPlot', 'SlicePlot', 'EDFPlot']

// an element's `clientWidth` is whole pixels, the width Plotly lays its plot out at is not
const TOLERANCE_PX = 1

test(`every drawn chart has its container's width: when first drawn, after a resize on the Charts tab and after one while the tab is hidden`, async ({ page }) => {
    const errors = collectPageErrors(page)
    const backend = await FakeBackend.attach(page)
    await runExperiment(page, backend, readFixture('EnergyExperiment'), SELECTION)

    const blocks = page.locator('.chart-block')
    await expect(blocks).toHaveCount(SELECTION.length)

    // the behavior: the plot of each chart is as wide as its element (Plotly lays a plot out at the width its element
    // has when it draws, and the chart lays it out again when the element changes)
    const expectPlotsFillElements = async (when: string) => {
        for (const block of await blocks.all()) {
            const chart = await block.evaluate(element => element.className.match(/chart-block--\S+/)?.[0] ?? 'a chart block')
            const plot = block.locator('.js-plotly-plot')
            await expect(plot, `${when}: ${chart} is drawn`).toHaveCount(1)
            // the width of the first `.main-svg` is the plot's (NaN without one); the gap, in px
            await expect.poll(
                () => plot.evaluate(element => Math.abs(Number(element.querySelector('.main-svg')?.getAttribute('width')) - element.clientWidth)),
                { message: `${when}: the plot of ${chart} differs from its element by` }
            ).toBeLessThanOrEqual(TOLERANCE_PX)
        }
    }

    // the test's own precondition: the window's resize has reached every element, or the check after it would pass
    // without a layout
    const elementWidths = (): Promise<number[]> => blocks.locator('.js-plotly-plot').evaluateAll(elements => elements.map(element => element.clientWidth))
    const expectElementsResized = async (when: string, before: number[]) => {
        await expect.poll(
            async () => (await elementWidths()).every((width, index) => Math.abs(width - before[index]) > TOLERANCE_PX),
            { message: `${when}: every element has another width than before` }
        ).toBe(true)
    }

    await expectPlotsFillElements('after the first drawing')
    const first = await elementWidths()

    await page.setViewportSize({ width: 1000, height: 720 })
    await expectElementsResized('after a resize on the Charts tab', first)
    await expectPlotsFillElements('after a resize on the Charts tab')
    const resized = await elementWidths()

    // the charts' blocks are hidden while another tab is open: the window changes while they have no width
    await page.getByRole('tab', { name: 'Info' }).click()
    await expect(blocks.filter({ visible: true })).toHaveCount(0)
    await page.setViewportSize({ width: 1600, height: 720 })
    await page.getByRole('tab', { name: 'Charts' }).click()
    await expectElementsResized('after a resize while the Charts tab is hidden', resized)
    await expectPlotsFillElements('after a resize while the Charts tab is hidden')

    // a layout that fails is only logged
    expect(errors, 'console and page errors').toEqual([])
})
