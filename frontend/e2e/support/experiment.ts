import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import type { ExperimentDescription, SearchSpaceRegion } from '@/entities/experiment/model/experiment.model'
import { parseJsonWithInfinity } from '@/shared/lib/parseJsonWithInfinity'
import { stringifyWithInfinity } from '@/shared/lib/stringifyWithInfinity'
import type { FakeBackend } from './fake-backend'

// a configuration as a `new` event of subtype `configuration` carries it (main-node's `_build_task_message`): its
// parameters, in the field main-node names `parameters`, and its results, the average of its tasks
export interface MeasuredConfiguration {
    parameters: Record<string, unknown>
    results: Record<string, unknown>
}

// what e2e/fixtures/generate.py writes
export interface Fixture {
    // the product configuration the events come from, relative to main_node/
    source: string
    description_event: { experiment_id: string, experiment_description: ExperimentDescription, regions: SearchSpaceRegion[] }
    // the `crash` event of subtype `experiment` that main-node sends when the experiment crashes
    crash_event: { experiment_id: string | null, reason: string }
    // the `new` events: each a list of measured configurations (main-node may send several in one; the fixtures' events hold one each)
    new_events: MeasuredConfiguration[][]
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

// sends one `new` event, as main-node does
export function sendNewEvent(backend: FakeBackend, event: MeasuredConfiguration[]): void {
    backend.send('front_new_queue', 'configuration', stringifyWithInfinity(event))
}

// sends the crash event of `fixture`, as main-node does when the experiment crashes
export function sendCrashEvent(backend: FakeBackend, fixture: Fixture): void {
    backend.send('front_crash_queue', 'experiment', stringifyWithInfinity(fixture.crash_event))
}

// The page's errors from now on: what it logs with `console.error` (a chart that fails to render only logs) and its
// uncaught errors. Call it before the page opens.
export function collectPageErrors(page: Page): string[] {
    const errors: string[] = []
    page.on('console', message => {
        if (message.type() === 'error') errors.push(`console.error: ${message.text()}`)
    })
    page.on('pageerror', error => errors.push(`uncaught: ${error.message}`))
    return errors
}

// Uploads the product configuration of `fixture`, as the user does with the Upload button (disabled while an experiment runs).
export async function uploadExperiment(page: Page, fixture: Fixture): Promise<void> {
    // the page's only file input, which has no label
    await page.locator('input[type=file]').setInputFiles(fileURLToPath(new URL(`../../../main_node/${fixture.source}`, import.meta.url)))
    await page.getByRole('button', { name: 'Upload Experiment' }).click()
}

/**
 * Runs the experiment of `fixture` in the app as main-node would: the app is opened, the scenario's product
 * configuration uploaded and started, then the description event (with the test's `plots` as its PlotSelection) and the
 * fixture's `new` events arrive, and the Charts tab is opened. With `holdLastEvent` the last `new` event is not
 * sent: the test sends it later with `sendNewEvent`, to see the charts take its configurations.
 * Start comes first because the "Visible charts" checkboxes are enabled only after it.
 * The fake backend must be attached to the page before: `const backend = await FakeBackend.attach(page)`.
 */
export async function runExperiment(page: Page, backend: FakeBackend, fixture: Fixture, plots: PlotName[], { holdLastEvent = false } = {}): Promise<void> {
    await page.goto('/')
    for (const queue of QUEUES) await backend.subscribed(queue)

    await uploadExperiment(page, fixture)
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
    for (const event of holdLastEvent ? fixture.new_events.slice(0, -1) : fixture.new_events) {
        sendNewEvent(backend, event)
    }

    await page.getByRole('tab', { name: 'Charts' }).click()
}
