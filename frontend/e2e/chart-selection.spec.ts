import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { collectPageErrors, readFixture, runExperiment, sendNewEvent } from './support/experiment'
import type { Fixture, PlotName, MeasuredConfiguration } from './support/experiment'
import { regionLabel, configurationsOfRegion } from '@/entities/experiment/lib/regions'
import { isAxisParameter, isCategoricalAxisParameter } from '@/entities/experiment/lib/search-space'

// every chart of the app: its name in PlotSelection, its name in the "Visible charts" menu and its block's class
const CHARTS: { plot: PlotName, name: string, block: string }[] = [
    { plot: 'OptimizationHistory', name: 'Optimization History', block: 'chart-block--opt-hist' },
    { plot: 'ParallelCoordinates', name: 'Parallel Coordinates', block: 'chart-block--parallel' },
    { plot: 'RankPlot', name: 'Rank Plot', block: 'chart-block--rank' },
    { plot: 'SlicePlot', name: 'Slice Plot', block: 'chart-block--slice' },
    { plot: 'EDFPlot', name: 'EDF Plot', block: 'chart-block--edf' },
    { plot: 'Heatmap', name: 'Heatmap', block: 'chart-block--heatmap' },
    // never selected here: these three are computed by main-node over the plot RPC, which the fake backend does not
    // answer
    { plot: 'HyperparameterImportances', name: 'Hyperparameter Importances', block: 'chart-block--hyp-imp' },
    { plot: 'ContourPlot', name: 'Contour Plot', block: 'chart-block--contour' },
    { plot: 'ParetoFront', name: 'Pareto Front', block: 'chart-block--pareto' }
]

// the experiment each selection runs: hh_experiment is hierarchical, EnergyExperiment flat, and the Heatmap needs a
// search space of nominal and ordinal parameters only, which hh_experiment is not
const SELECTIONS: { fixture: string, plots: PlotName[] }[] = [
    { fixture: 'hh_experiment', plots: ['OptimizationHistory', 'ParallelCoordinates', 'RankPlot'] },
    { fixture: 'hh_experiment', plots: ['SlicePlot', 'EDFPlot'] },
    { fixture: 'EnergyExperiment', plots: ['Heatmap', 'RankPlot', 'SlicePlot', 'ParallelCoordinates'] }
]

// the charts that draw a panel per region, with the rules of their panels: `axis` filters the parameters a region needs
// two of to be plotted, `message` is shown in the others (the Heatmap has none: no fixture has such a region), `points`
// marks a scatter whose points are elements, one per configuration. Parallel Coordinates' lines are WebGL, and its panels
// are out of range here (webgl.spec.ts covers them).
const REGION_CHARTS: { plot: PlotName, axis?: typeof isAxisParameter, message?: string, points?: boolean }[] = [
    { plot: 'ParallelCoordinates' },
    { plot: 'SlicePlot', points: true },
    { plot: 'RankPlot', axis: isAxisParameter, message: 'Not enough parameters', points: true },
    { plot: 'Heatmap', axis: isCategoricalAxisParameter, points: true }
]

// the charts of one plot, whose points are not elements: `expectDrawn` reads the first trace Plotly was given, a value
// per configuration of the experiment (Optimization History's results, EDF's first objective)
const WHOLE_CHARTS: PlotName[] = ['OptimizationHistory', 'EDFPlot']

type RegionChart = (typeof REGION_CHARTS)[number]
const plottedRegions = (chart: RegionChart, fixture: Fixture) =>
    fixture.description_event.regions.filter(region => !chart.axis || region.Parameters.filter(chart.axis).length >= 2)

// the graph div of a drawn Plotly chart holds the traces it was given
type GraphDiv = HTMLElement & { data?: { x?: unknown[] }[] }

const namesOf = (plots: PlotName[]) => CHARTS.filter(chart => plots.includes(chart.plot)).map(chart => chart.name)

const openMenu = async (page: Page) => {
    await page.getByRole('button', { name: 'Visible charts' }).click()
    // Vuetify's menu has no role: it is the overlay that holds the "Visible charts" list
    return page.locator('.v-menu', { hasText: 'Visible charts' })
}

// the blocks of the Charts tab are exactly the selected charts: a selected chart has its block, shown while its
// checkbox is on and hidden (still in the DOM, as a chart keeps its state while hidden) when it is off, and an
// unselected chart has no block at all. The shown blocks are asserted first: they wait for the description to arrive,
// so the absences, which pass at once, are not checked before it has.
async function expectBlocks(page: Page, selected: PlotName[], shown: PlotName[] = selected) {
    const blockOf = (chart: (typeof CHARTS)[number]) => page.locator(`.${chart.block}`)
    for (const chart of CHARTS.filter(chart => shown.includes(chart.plot))) {
        await expect(blockOf(chart), `${chart.name} is shown`).toBeVisible()
    }
    for (const chart of CHARTS.filter(chart => selected.includes(chart.plot) && !shown.includes(chart.plot))) {
        await expect(blockOf(chart), `${chart.name} is in the DOM`).toHaveCount(1)
        await expect(blockOf(chart), `${chart.name} is hidden`).toBeHidden()
    }
    for (const chart of CHARTS.filter(chart => !selected.includes(chart.plot))) {
        await expect(blockOf(chart), `${chart.name} has no block`).toHaveCount(0)
    }
}

// the panels of the selected region charts follow the experiment's regions (App.vue's loops): a plot in each region
// that has enough parameters, and the message in the others; a title per region, in order, when there is more than
// one. The plots are asserted first: they wait for the panels, so the absences (no title, no message), which pass at
// once, are not checked before the panels have rendered.
async function expectRegionPanels(page: Page, fixture: Fixture, plots: PlotName[]) {
    const regions = fixture.description_event.regions
    for (const chart of REGION_CHARTS.filter(chart => plots.includes(chart.plot))) {
        const { name, block: blockClass } = CHARTS.find(entry => entry.plot === chart.plot)!
        const block = page.locator(`.${blockClass}`)
        const plotted = plottedRegions(chart, fixture).length
        await expect(block.getByTestId('region-plot'), `${name} plots`).toHaveCount(plotted)
        if (chart.message) {
            await expect(block.getByText(chart.message), `${name} messages`).toHaveCount(regions.length - plotted)
        }
        if (regions.length > 1) {
            await expect(block.locator('.region-title'), `${name} titles`).toHaveText(regions.map(regionLabel))
        } else {
            await expect(block.locator('.region-title'), `${name} has no title`).toHaveCount(0)
        }
    }
}

// the shown charts have drawn `configurations`: a whole chart is one Plotly plot; of a chart with points, the plot of
// each plotted region (they come in the order of the regions) is a Plotly plot with one point per configuration of its
// region (no final event is sent: the Heatmap's solution would be one more point)
async function expectDrawn(page: Page, fixture: Fixture, plots: PlotName[], configurations: MeasuredConfiguration[]) {
    const blockOf = (plot: PlotName) => page.locator(`.${CHARTS.find(entry => entry.plot === plot)!.block}`)
    for (const plot of WHOLE_CHARTS.filter(plot => plots.includes(plot))) {
        const graph = blockOf(plot).locator('.js-plotly-plot')
        await expect(graph, `${plot} is drawn`).toHaveCount(1)
        await expect.poll(() => graph.evaluate(element => (element as GraphDiv).data?.[0]?.x?.length), `${plot} values`)
            .toBe(configurations.length)
    }
    for (const chart of REGION_CHARTS.filter(chart => chart.points && plots.includes(chart.plot))) {
        const panels = blockOf(chart.plot).getByTestId('region-plot')
        for (const [index, region] of plottedRegions(chart, fixture).entries()) {
            const where = `${chart.plot}, ${regionLabel(region)}`
            await expect(panels.nth(index), `${where} is drawn`).toHaveClass(/js-plotly-plot/)
            await expect(panels.nth(index).locator('.scatterlayer .point'), `${where} points`)
                .toHaveCount(configurationsOfRegion(configurations, region).length)
        }
    }
}

for (const { fixture, plots } of SELECTIONS) {
    test(`${fixture}: a description selecting ${namesOf(plots).join(', ')} shows exactly those charts, with a panel per region, and they draw the configurations of each new event`, async ({ page }) => {
        const errors = collectPageErrors(page)
        const backend = await FakeBackend.attach(page)
        const experiment = readFixture(fixture)
        // the last event comes after the charts have drawn the others: a live update, not the first drawing
        await runExperiment(page, backend, experiment, plots, { holdLastEvent: true })

        await expectBlocks(page, plots)
        await expectRegionPanels(page, experiment, plots)
        const sent = experiment.new_events.slice(0, -1).flat()
        const heldBack = experiment.new_events[experiment.new_events.length - 1]
        await expectDrawn(page, experiment, plots, sent)

        // the held-back event must change the counts of each counted chart (it has a configuration in a region the chart
        // plots), or the check after it would pass without a redraw
        for (const chart of REGION_CHARTS.filter(chart => chart.points && plots.includes(chart.plot))) {
            const hasPointInPlottedRegion = plottedRegions(chart, experiment).some(region => configurationsOfRegion(heldBack, region).length > 0)
            expect(hasPointInPlottedRegion, `${chart.plot} plots a region of the held-back event`).toBe(true)
        }
        sendNewEvent(backend, heldBack)
        await expectDrawn(page, experiment, plots, [...sent, ...heldBack])

        // the menu lists exactly the selected charts, all checked
        const menu = await openMenu(page)
        await expect(menu.getByRole('checkbox')).toHaveCount(plots.length)
        for (const name of namesOf(plots)) {
            await expect(menu.getByRole('checkbox', { name, exact: true })).toBeChecked()
        }

        // a chart that fails to render only logs the error
        expect(errors, 'console and page errors').toEqual([])
    })
}

test('unchecking a chart in the menu hides its block and leaves the others', async ({ page }) => {
    const plots: PlotName[] = ['OptimizationHistory', 'ParallelCoordinates', 'RankPlot']
    const backend = await FakeBackend.attach(page)
    await runExperiment(page, backend, readFixture('hh_experiment'), plots)

    const menu = await openMenu(page)
    await menu.getByRole('checkbox', { name: 'Parallel Coordinates', exact: true }).uncheck()
    await expectBlocks(page, plots, ['OptimizationHistory', 'RankPlot'])

    await menu.getByRole('checkbox', { name: 'Parallel Coordinates', exact: true }).check()
    await expectBlocks(page, plots)
})
