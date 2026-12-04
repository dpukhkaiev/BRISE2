import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { FakeBackend } from './support/fake-backend'

// the app bar shows the tabs from 960 px and a drawer below; Info is the tab selected on opening, and its window shows
// "Info messages" before any experiment runs
const WIDE = { width: 1280, height: 720 }
const NARROW = { width: 800, height: 720 }

const infoWindow = (page: Page) => page.getByText('Info messages')

const openApp = async (page: Page, viewport: { width: number, height: number }) => {
    await FakeBackend.attach(page)
    await page.setViewportSize(viewport)
    await page.goto('/')
    await expect(infoWindow(page)).toBeVisible()
}

const openDrawer = async (page: Page) => {
    await page.getByRole('button', { name: 'Menu' }).click()
    return page.getByRole('navigation')
}

const LAYOUTS = [
    {
        name: 'the tabs',
        viewport: WIDE,
        openEditor: async (page: Page) => {
            await page.getByRole('tablist').getByText('Search Space Editor', { exact: true }).click()
        }
    },
    {
        name: 'the drawer',
        viewport: NARROW,
        openEditor: async (page: Page) => {
            await (await openDrawer(page)).getByText('Search Space Editor', { exact: true }).click()
        }
    }
]

for (const { name, viewport, openEditor } of LAYOUTS) {
    test(`the Search Space Editor opens in a dialog from ${name} and leaves the selected tab open`, async ({ page }) => {
        await openApp(page, viewport)

        await openEditor(page)

        const dialog = page.getByRole('dialog')
        await expect(dialog.getByText('Search Space Editor', { exact: true })).toBeVisible()

        await dialog.getByRole('button', { name: 'Close Dialog' }).click()

        await expect(dialog).toBeHidden()
        await expect(infoWindow(page)).toBeVisible()
    })
}

test('every entry of the tab bar has the same height and top', async ({ page }) => {
    await openApp(page, WIDE)

    const tabs = page.getByRole('tablist')
    const entries = await tabs.getByRole('tab').or(tabs.getByRole('button')).all()
    const boxes = (await Promise.all(entries.map(entry => entry.boundingBox()))).map(box => box!)

    const heights = boxes.map(box => box.height)
    const tops = boxes.map(box => box.y)
    expect(heights).toEqual(heights.map(() => heights[0]))
    expect(tops).toEqual(tops.map(() => tops[0]))
})

test('Waffle opens in a new page from the drawer and leaves the selected tab open', async ({ page }) => {
    await openApp(page, NARROW)

    // the address the tabs' Waffle entry links to, hidden in this layout
    const waffleHref = await page.getByRole('tab', { includeHidden: true })
        .filter({ hasText: /^\s*Waffle\s*$/ })
        .getAttribute('href')
    expect(waffleHref).not.toBeNull()
    const waffleUrl = new URL(waffleHref!)
    // no Waffle runs in the test: its address answers with a page
    await page.context().route(
        `${waffleUrl.origin}/**`,
        route => route.fulfill({ contentType: 'text/html', body: '<title>Waffle</title>' })
    )

    const opened = page.context().waitForEvent('page')
    await (await openDrawer(page)).getByText('Waffle', { exact: true }).click()

    await expect(await opened).toHaveURL(waffleUrl.href)
    await expect(infoWindow(page)).toBeVisible()
})
