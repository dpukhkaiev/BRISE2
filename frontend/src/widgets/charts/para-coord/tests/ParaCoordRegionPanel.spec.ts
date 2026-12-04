import { describe, it, expect } from 'vitest'
import { VCheckbox } from 'vuetify/components'
import RegionTitle from '@/entities/experiment/ui/RegionTitle.vue'
import { ParaCoord, ParaCoordRegionPanel } from '@/widgets/charts/para-coord'
import { mountPanel, mountPanelFully } from '@/widgets/charts/tests/support/mountRegionPanel'
import { ALPHA, BETA, FLAG, GAMMA, regionA, regionAB, regionB } from '@/widgets/charts/tests/support/searchSpaceFixture'

describe('ParaCoordRegionPanel', () => {
    it('selects all parameters of its region', () => {
        const wrapper = mountPanel(ParaCoordRegionPanel, {
            region: regionA,
            showTitle: false,
            paraCoordObjective: 'runtime'
        })

        expect(wrapper.findComponent(ParaCoord).props('paraCoordParams')).toEqual([ALPHA, FLAG, BETA])
    })

    it('selects all parameters of a new region', async () => {
        const wrapper = mountPanel(ParaCoordRegionPanel, {
            region: regionA,
            showTitle: false,
            paraCoordObjective: 'runtime'
        })

        await wrapper.setProps({ region: regionB })

        expect(wrapper.findComponent(ParaCoord).props('paraCoordParams')).toEqual([GAMMA])
    })

    it('shows the region title only when asked to', async () => {
        const wrapper = mountPanel(ParaCoordRegionPanel, {
            region: regionA,
            showTitle: true,
            paraCoordObjective: 'runtime'
        })

        expect(wrapper.findComponent(RegionTitle).props('region')).toEqual(regionA)

        await wrapper.setProps({ showTitle: false })

        expect(wrapper.findComponent(RegionTitle).exists()).toBe(false)
    })

    it('keeps the last selected parameter checked', async () => {
        const wrapper = mountPanelFully(ParaCoordRegionPanel, {
            region: regionAB,
            showTitle: false,
            paraCoordObjective: 'runtime'
        }, 'ParaCoord')

        const [alphaBox, betaBox] = wrapper.findAllComponents(VCheckbox)
        expect(alphaBox.props('disabled')).toBe(false)
        expect(betaBox.props('disabled')).toBe(false)

        await betaBox.find('input').setValue(false)

        expect(wrapper.findComponent(ParaCoord).props('paraCoordParams')).toEqual([ALPHA])
        expect(wrapper.findAllComponents(VCheckbox)[0].props('disabled')).toBe(true)
        expect(wrapper.findAllComponents(VCheckbox)[1].props('disabled')).toBe(false)
    })

    it('lists the parameters of its region by their own names', async () => {
        const wrapper = mountPanelFully(ParaCoordRegionPanel, {
            region: regionA,
            showTitle: false,
            paraCoordObjective: 'runtime'
        }, 'ParaCoord')

        expect(wrapper.findAllComponents(VCheckbox).map(checkbox => checkbox.text())).toEqual(['alpha', 'flag', 'beta'])

        await wrapper.findAllComponents(VCheckbox)[2].find('input').setValue(false)

        expect(wrapper.findComponent(ParaCoord).props('paraCoordParams')).toEqual([ALPHA, FLAG])
    })

    it('gives its chart its active flag, true by default', async () => {
        const wrapper = mountPanel(ParaCoordRegionPanel, {
            region: regionA,
            showTitle: false,
            paraCoordObjective: 'runtime'
        })
        expect(wrapper.findComponent(ParaCoord).props('active')).toBe(true)

        await wrapper.setProps({ active: false })
        expect(wrapper.findComponent(ParaCoord).props('active')).toBe(false)

        await wrapper.setProps({ active: true })
        expect(wrapper.findComponent(ParaCoord).props('active')).toBe(true)
    })
})
