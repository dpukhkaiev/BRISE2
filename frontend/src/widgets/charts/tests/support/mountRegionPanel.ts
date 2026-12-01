import { mount, shallowMount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'

const vuetify = createVuetify({ components, directives })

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
    global: {
        plugins: [vuetify, createPinia()],
        stubs: { [chart]: true }
    }
})
