import { describe, it, expect } from 'vitest'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { Contour, ContourRegionPanel } from '@/widgets/charts/contour'
import { mountPanel } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, BETA, GAMMA, alpha, gamma, regionA, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('ContourRegionPanel', () => {
    it('selects the first two parameters of its region that can span an axis', () => {
        const wrapper = mountPanel(ContourRegionPanel, {
            region: regionA,
            showTitle: false,
            contourObjective: 'runtime'
        })

        const contour = wrapper.findComponent(Contour)
        expect(contour.props('contourParam1')).toBe(ALPHA)
        expect(contour.props('contourParam2')).toBe(BETA)
    })

    it('selects the first two parameters of a new region that can span an axis', async () => {
        const wrapper = mountPanel(ContourRegionPanel, {
            region: regionA,
            showTitle: false,
            contourObjective: 'runtime'
        })

        await wrapper.setProps({ region: { ActivationCategory: 'root', Parameters: [gamma, alpha] } })

        const chart = wrapper.findComponent(Contour)
        expect(chart.props('contourParam1')).toBe(GAMMA)
        expect(chart.props('contourParam2')).toBe(ALPHA)
    })

    it('explains instead of plotting a region with fewer than two parameters', () => {
        const wrapper = mountPanel(ContourRegionPanel, {
            region: regionB,
            showTitle: false,
            contourObjective: 'runtime'
        })

        expect(wrapper.findComponent(Contour).exists()).toBe(false)
        expect(wrapper.text()).toContain('Not enough parameters in this region for a contour plot.')
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(ContourRegionPanel, {
            region: regionA,
            showTitle: true,
            contourObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(regionA)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(ContourRegionPanel, {
            region: regionA,
            showTitle: false,
            contourObjective: 'runtime'
        })
        expect(wrapper.findComponent(Contour).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(Contour).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(Contour).props('active')).toBe(true)
    })
})
