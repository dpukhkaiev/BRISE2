import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { readFixture, runExperiment } from './support/experiment'
import type { Fixture, PlotName } from './support/experiment'
import { regionLabel } from '@/entities/experiment/lib/regions'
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

// the charts that draw a panel per region. A chart with `axis` plots a region with at least two parameters that
// pass it and shows `message` in the others (the panels' rules: the app's own parameter filters, the threshold of two
// restated from the panels); the others plot every region. The Heatmap has no `message`: no fixture has a region it
// cannot plot, so its message would never appear
const REGION_CHARTS: { plot: PlotName, axis?: typeof isAxisParameter, message?: string }[] = [
    { plot: 'ParallelCoordinates' },
    { plot: 'SlicePlot' },
    { plot: 'RankPlot', axis: isAxisParameter, message: 'Not enough parameters' },
    { plot: 'Heatmap', axis: isCategoricalAxisParameter }
]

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
        const { axis } = chart
        const plotted = regions.filter(region => !axis || region.Parameters.filter(axis).length >= 2).length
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

for (const { fixture, plots } of SELECTIONS) {
    test(`${fixture}: a description selecting ${namesOf(plots).join(', ')} shows exactly those charts, with a panel per region`, async ({ page }) => {
        const backend = await FakeBackend.attach(page)
        const experiment = readFixture(fixture)
        await runExperiment(page, backend, experiment, plots)

        await expectBlocks(page, plots)
        await expectRegionPanels(page, experiment, plots)

        // the menu lists exactly the selected charts, all checked
        const menu = await openMenu(page)
        await expect(menu.getByRole('checkbox')).toHaveCount(plots.length)
        for (const name of namesOf(plots)) {
            await expect(menu.getByRole('checkbox', { name, exact: true })).toBeChecked()
        }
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
