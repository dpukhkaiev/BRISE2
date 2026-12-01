import { describe, it, expect } from 'vitest'
import { VSelect } from 'vuetify/components'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { Heatmap, HeatmapRegionPanel } from '@/widgets/charts/heatmap'
import { mountPanel } from '@/widgets/charts/tests/support/mountRegionPanel'
import { N0, N1, O1, alpha, beta, flag, flatCategoricalRegion, n0, n1, o1 } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('HeatmapRegionPanel', () => {
    it('selects the first two parameters of its region', () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        const heatmap = wrapper.findComponent(Heatmap)
        expect(heatmap.props('heatmapParam1')).toBe(N0)
        expect(heatmap.props('heatmapParam2')).toBe(N1)
    })

    it('selects the first two parameters of a new region', async () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        await wrapper.setProps({ region: { ActivationCategory: 'root', Parameters: [o1, n1] } })

        const heatmap = wrapper.findComponent(Heatmap)
        expect(heatmap.props('heatmapParam1')).toBe(O1)
        expect(heatmap.props('heatmapParam2')).toBe(N1)
    })

    it('never offers the parameter chosen for one axis on the other axis', () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        const [axis1, axis2] = wrapper.findAllComponents(VSelect)
        expect(axis1.props('items')).toEqual([N0, O1])
        expect(axis2.props('items')).toEqual([N1, O1])
    })

    it('draws the parameter selected for an axis and offers the other axis the rest', async () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        await wrapper.findAllComponents(VSelect)[0].vm.$emit('update:modelValue', O1)

        const heatmap = wrapper.findComponent(Heatmap)
        expect(heatmap.props('heatmapParam1')).toBe(O1)
        expect(heatmap.props('heatmapParam2')).toBe(N1)
        expect(wrapper.findAllComponents(VSelect)[1].props('items')).toEqual([N0, N1])
    })

    it('gives its region and the objective to the heatmap', () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        const heatmap = wrapper.findComponent(Heatmap)
        expect(heatmap.props('region')).toEqual(flatCategoricalRegion)
        expect(heatmap.props('heatmapObjective')).toBe('runtime')
    })

    it('explains instead of drawing a region with fewer than two parameters', () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: { ActivationCategory: 'root', Parameters: [n0] },
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        expect(wrapper.findComponent(Heatmap).exists()).toBe(false)
        expect(wrapper.text()).toContain('Not enough categorical parameters in this region for a heatmap.')
    })

    it('offers only the nominal and ordinal parameters with two categories or more', () => {
        // the numeric parameters and the single-category one come first and between, so the defaults skip them
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: { ActivationCategory: 'root', Parameters: [alpha, n0, beta, flag, n1, o1] },
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        const [axis1, axis2] = wrapper.findAllComponents(VSelect)
        expect(axis1.props('items')).toEqual([N0, O1])
        expect(axis2.props('items')).toEqual([N1, O1])
        const heatmap = wrapper.findComponent(Heatmap)
        expect(heatmap.props('heatmapParam1')).toBe(N0)
        expect(heatmap.props('heatmapParam2')).toBe(N1)
    })

    it('explains instead of drawing a region with fewer than two categorical parameters', () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: { ActivationCategory: 'root', Parameters: [alpha, n0, beta, flag] },
            showTitle: false,
            heatmapObjective: 'runtime'
        })

        expect(wrapper.findComponent(Heatmap).exists()).toBe(false)
        expect(wrapper.text()).toContain('Not enough categorical parameters in this region for a heatmap.')
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: true,
            heatmapObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(flatCategoricalRegion)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(HeatmapRegionPanel, {
            region: flatCategoricalRegion,
            showTitle: false,
            heatmapObjective: 'runtime'
        })
        expect(wrapper.findComponent(Heatmap).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(Heatmap).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(Heatmap).props('active')).toBe(true)
    })
})
