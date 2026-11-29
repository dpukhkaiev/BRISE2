import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import type { ExperimentDescription, SearchSpaceRegion } from '@/entities/experiment/model/experiment.model'
import { parseJsonWithInfinity } from '@/shared/lib/parseJsonWithInfinity'
import { stringifyWithInfinity } from '@/shared/lib/stringifyWithInfinity'
import type { FakeBackend } from './fake-backend'

// what e2e/fixtures/generate.py writes
export interface Fixture {
    // the product configuration the events come from, relative to main_node/
    source: string
    description_event: { experiment_description: ExperimentDescription, regions: SearchSpaceRegion[] }
    // one `new` event per configuration: a list of one { configurations, results }
    new_events: unknown[]
}

// the fixture holds what Python writes, as main-node sends it: an unbounded objective's boundary is a bare `Infinity`
export function readFixture(name: string): Fixture {
    return parseJsonWithInfinity(readFileSync(new URL(`../fixtures/${name}.json`, import.meta.url), 'utf8'))
}

// the names of PlotSelection.Plot in the product configuration, one per chart of the app
export type PlotName =
    | 'OptimizationHistory' | 'ParallelCoordinates' | 'RankPlot' | 'HyperparameterImportances' | 'SlicePlot'
    | 'ContourPlot' | 'ParetoFront' | 'EDFPlot' | 'Heatmap'

const QUEUES = ['front_experiment_queue', 'front_new_queue']

/**
 * Runs the experiment of `fixture` in the app as main-node would: the app is opened, the scenario's product
 * configuration uploaded and started, then the description event (with the test's `plots` as its PlotSelection) and a
 * `new` event per configuration arrive, and the Charts tab is opened.
 * Start comes first because the "Visible charts" checkboxes are enabled only after it.
 * The fake backend must be attached to the page before: `const backend = await FakeBackend.attach(page)`.
 */
export async function runExperiment(page: Page, backend: FakeBackend, fixture: Fixture, plots: PlotName[]): Promise<void> {
    await page.goto('/')
    for (const queue of QUEUES) await backend.subscribed(queue)

    // the page's only file input, which has no label
    await page.locator('input[type=file]').setInputFiles(fileURLToPath(new URL(`../../../main_node/${fixture.source}`, import.meta.url)))
    await page.getByRole('button', { name: 'Upload Experiment' }).click()
    // Start is enabled once the app's STOMP client is connected
    const start = page.getByRole('button', { name: 'Start' })
    await expect(start).toBeEnabled()
    await start.click()

    // the test's own selection, not the product configuration's: the test states its input, and the charts main-node
    // computes (Hyperparameter Importances, Contour, Pareto Front) stay out unless the test asks, as the fake backend
    // answers no plot request
    const description = structuredClone(fixture.description_event)
    description.experiment_description.PlotSelection = { Plot: Object.fromEntries(plots.map(plot => [plot, {}])) }
    backend.send('front_experiment_queue', 'description', stringifyWithInfinity(description))
    for (const event of fixture.new_events) {
        backend.send('front_new_queue', 'configuration', stringifyWithInfinity(event))
    }

    await page.getByRole('tab', { name: 'Charts' }).click()
}
