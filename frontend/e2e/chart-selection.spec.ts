import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { readFixture, runExperiment } from './support/experiment'
import type { PlotName } from './support/experiment'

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

for (const { fixture, plots } of SELECTIONS) {
    test(`${fixture}: a description selecting ${namesOf(plots).join(', ')} shows exactly those charts`, async ({ page }) => {
        const backend = await FakeBackend.attach(page)
        await runExperiment(page, backend, readFixture(fixture), plots)

        await expectBlocks(page, plots)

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
