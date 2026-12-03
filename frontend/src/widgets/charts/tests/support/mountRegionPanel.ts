import { enableAutoUnmount, mount, shallowMount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, vi } from 'vitest'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'

const vuetify = createVuetify({ components, directives })

// a full mount is attached to the document, where a select's menu opens, and goes with its test
enableAutoUnmount(afterEach)

// the panel with its children stubbed
export const mountPanel = (panel: any, props: Record<string, unknown>) => shallowMount(panel, {
    props,
    global: {
        plugins: [vuetify, createPinia()]
    }
})

// the panel with its pickers rendered; only the chart, given by its component name, is stubbed
export const mountPanelFully = (panel: any, props: Record<string, unknown>, chart: string) => mount(panel, {
    props,
    attachTo: document.body,
    global: {
        plugins: [vuetify, createPinia()],
        stubs: { [chart]: true }
    }
})

// opens the menu of a select and returns its items, in order; a menu that was open before stays in the document, so
// the items are those of the menu the select names in `aria-controls`
export async function openMenu(select: VueWrapper<any>): Promise<HTMLElement[]> {
    await select.find('.v-field').trigger('mousedown')
    const menu = select.find('[aria-controls]').attributes('aria-controls')!
    const items = () => Array.from(document.querySelectorAll<HTMLElement>(`#${menu} .v-list-item`))
    await vi.waitFor(() => expect(items().length).toBeGreaterThan(0))
    return items()
}
