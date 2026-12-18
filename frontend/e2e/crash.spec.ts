import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'
import { collectPageErrors, readFixture, sendCrashEvent, uploadExperiment } from './support/experiment'

// the app with an experiment started and crashed, as the user sees it: the uploaded product configuration is started
// and main-node's crash event arrives
// the banner of the crash: the alert with its title, as the snackbar shows the reason too
const crashBanner = (page: Page) => page.getByRole('alert').filter({ has: page.getByText('Experiment crashed', { exact: true }) })

const startCrashedExperiment = async (page: Page) => {
    const backend = await FakeBackend.attach(page)
    const fixture = readFixture('EnergyExperiment')
    await page.goto('/')
    await backend.subscribed('front_crash_queue')
    await uploadExperiment(page, fixture)
    const start = page.getByRole('button', { name: 'Start' })
    await expect(start).toBeEnabled()
    await start.click()
    await expect(start).toBeDisabled()
    sendCrashEvent(backend, fixture)
    return { fixture, start }
}

test('a crash ends the run and shows its reason in a banner, which the user can close', async ({ page }) => {
    const errors = collectPageErrors(page)
    const { fixture, start } = await startCrashedExperiment(page)

    const banner = crashBanner(page)
    await expect(banner).toContainText(fixture.crash_event.reason)
    await expect(start).toBeEnabled()
    await expect(page.getByRole('button', { name: 'Stop' })).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Save Experiment' })).toHaveCount(0)

    await banner.getByRole('button', { name: 'Close' }).click()

    await expect(banner).toHaveCount(0)
    expect(errors).toEqual([])
})

test('a new Start hides the banner of the crash', async ({ page }) => {
    const errors = collectPageErrors(page)
    const { start } = await startCrashedExperiment(page)
    await expect(crashBanner(page)).toBeVisible()
    await expect(start).toBeEnabled()

    await start.click()

    await expect(crashBanner(page)).toHaveCount(0)
    expect(errors).toEqual([])
})
