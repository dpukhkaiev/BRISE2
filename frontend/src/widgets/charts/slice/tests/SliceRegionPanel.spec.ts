import { describe, it, expect } from 'vitest'
import { nextTick } from 'vue'
import { VSelect } from 'vuetify/components'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { Slice, SliceRegionPanel } from '@/widgets/charts/slice'
import { mountPanel, mountPanelFully, openMenu } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, BETA, GAMMA, regionAB, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('SliceRegionPanel', () => {
    it('selects the first parameter of its region', () => {
        const wrapper = mountPanel(SliceRegionPanel, {
            region: regionAB,
            showTitle: false,
            sliceObjective: 'runtime'
        })

        expect(wrapper.findComponent(Slice).props('sliceParam')).toBe(ALPHA)
    })

    it('selects the first parameter of a new region', async () => {
        const wrapper = mountPanel(SliceRegionPanel, {
            region: regionAB,
            showTitle: false,
            sliceObjective: 'runtime'
        })

        await wrapper.setProps({ region: regionB })

        expect(wrapper.findComponent(Slice).props('sliceParam')).toBe(GAMMA)
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(SliceRegionPanel, {
            region: regionAB,
            showTitle: true,
            sliceObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(regionAB)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('lists the parameters of its region by their own names', async () => {
        const wrapper = mountPanelFully(SliceRegionPanel, {
            region: regionAB,
            showTitle: false,
            sliceObjective: 'runtime'
        }, 'Slice')
        const selects = wrapper.findAllComponents(VSelect)

        expect(selects.map(select => select.find('.v-select__selection-text').text())).toEqual(['alpha'])

        const items = await openMenu(selects[0])
        expect(items.map(item => item.textContent)).toEqual(['alpha', 'beta'])

        items[1].click()
        await nextTick()

        expect(wrapper.findComponent(Slice).props('sliceParam')).toBe(BETA)
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(SliceRegionPanel, {
            region: regionAB,
            showTitle: false,
            sliceObjective: 'runtime'
        })
        expect(wrapper.findComponent(Slice).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(Slice).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(Slice).props('active')).toBe(true)
    })
})
