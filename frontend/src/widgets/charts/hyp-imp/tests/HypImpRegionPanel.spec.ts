import { describe, it, expect } from 'vitest'
import { VCheckbox } from 'vuetify/components'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { HypImp, HypImpRegionPanel } from '@/widgets/charts/hyp-imp'
import { mountPanel, mountPanelFully } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, BETA, FLAG, GAMMA, regionA, regionAB, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('HypImpRegionPanel', () => {
    it('selects all parameters of its region', () => {
        const wrapper = mountPanel(HypImpRegionPanel, {
            region: regionA,
            showTitle: false,
            hypImpObjective: 'runtime'
        })

        expect(wrapper.findComponent(HypImp).props('hypImpParams')).toEqual([ALPHA, FLAG, BETA])
    })

    it('selects all parameters of a new region', async () => {
        const wrapper = mountPanel(HypImpRegionPanel, {
            region: regionA,
            showTitle: false,
            hypImpObjective: 'runtime'
        })

        await wrapper.setProps({ region: regionB })

        expect(wrapper.findComponent(HypImp).props('hypImpParams')).toEqual([GAMMA])
    })

    it('keeps the last selected parameter checked', async () => {
        const wrapper = mountPanelFully(HypImpRegionPanel, {
            region: regionAB,
            showTitle: false,
            hypImpObjective: 'runtime'
        }, 'HypImp')

        const [alphaBox, betaBox] = wrapper.findAllComponents(VCheckbox)
        expect(alphaBox.props('disabled')).toBe(false)
        expect(betaBox.props('disabled')).toBe(false)

        await betaBox.find('input').setValue(false)

        expect(wrapper.findComponent(HypImp).props('hypImpParams')).toEqual([ALPHA])
        expect(wrapper.findAllComponents(VCheckbox)[0].props('disabled')).toBe(true)
        expect(wrapper.findAllComponents(VCheckbox)[1].props('disabled')).toBe(false)
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(HypImpRegionPanel, {
            region: regionA,
            showTitle: true,
            hypImpObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(regionA)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('lists the parameters of its region by their own names', async () => {
        const wrapper = mountPanelFully(HypImpRegionPanel, {
            region: regionA,
            showTitle: false,
            hypImpObjective: 'runtime'
        }, 'HypImp')

        expect(wrapper.findAllComponents(VCheckbox).map(checkbox => checkbox.text())).toEqual(['alpha', 'flag', 'beta'])

        await wrapper.findAllComponents(VCheckbox)[2].find('input').setValue(false)

        expect(wrapper.findComponent(HypImp).props('hypImpParams')).toEqual([ALPHA, FLAG])
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(HypImpRegionPanel, {
            region: regionA,
            showTitle: false,
            hypImpObjective: 'runtime'
        })
        expect(wrapper.findComponent(HypImp).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(HypImp).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(HypImp).props('active')).toBe(true)
    })
})
