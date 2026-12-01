import { describe, it, expect } from 'vitest'
import { VSelect } from 'vuetify/components'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { Rank, RankRegionPanel } from '@/widgets/charts/rank'
import { mountPanel } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, BETA, GAMMA, alpha, gamma, regionA, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('RankRegionPanel', () => {
    it('selects the first two parameters of its region that can span an axis', () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionA,
            showTitle: false,
            rankObjective: 'runtime'
        })

        const rank = wrapper.findComponent(Rank)
        expect(rank.props('rankParam1')).toBe(ALPHA)
        expect(rank.props('rankParam2')).toBe(BETA)
    })

    it('never offers the parameter chosen for one axis on the other axis', () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionA,
            showTitle: false,
            rankObjective: 'runtime'
        })

        const [axis1, axis2] = wrapper.findAllComponents(VSelect)
        expect(axis1.props('items')).toEqual([ALPHA])
        expect(axis2.props('items')).toEqual([BETA])
    })

    it('selects the first two parameters of a new region that can span an axis', async () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionA,
            showTitle: false,
            rankObjective: 'runtime'
        })

        await wrapper.setProps({ region: { ActivationCategory: 'root', Parameters: [gamma, alpha] } })

        const chart = wrapper.findComponent(Rank)
        expect(chart.props('rankParam1')).toBe(GAMMA)
        expect(chart.props('rankParam2')).toBe(ALPHA)
    })

    it('explains instead of plotting a region with fewer than two parameters', () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionB,
            showTitle: false,
            rankObjective: 'runtime'
        })

        expect(wrapper.findComponent(Rank).exists()).toBe(false)
        expect(wrapper.text()).toContain('Not enough parameters in this region for a rank plot.')
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionA,
            showTitle: true,
            rankObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(regionA)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(RankRegionPanel, {
            region: regionA,
            showTitle: false,
            rankObjective: 'runtime'
        })
        expect(wrapper.findComponent(Rank).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(Rank).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(Rank).props('active')).toBe(true)
    })
})
