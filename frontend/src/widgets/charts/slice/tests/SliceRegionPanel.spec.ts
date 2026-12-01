import { describe, it, expect } from 'vitest'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { Slice, SliceRegionPanel } from '@/widgets/charts/slice'
import { mountPanel } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, GAMMA, regionAB, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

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
