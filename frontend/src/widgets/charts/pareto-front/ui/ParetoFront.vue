<script setup lang="ts">
import { ref, watch } from 'vue'
import { usePlotStore, type PointExp } from '../../../../entities/main/model/plot.store'
import { renderParetoFront } from '../render'
import { storeToRefs } from 'pinia'
import { MainClientApi } from '../../../../entities/main/api/main.client.store'
import { useMainEventStore } from '../../../../entities/main'
import { useChartRender, PLOT_REQUEST_INTERVAL_MS } from '../../model/use-chart-render'

const plotStore = usePlotStore()
const store = useMainEventStore()
const { allRes } = storeToRefs(plotStore)
const { plotlyInstance } = storeToRefs(store)
const paretofront = ref<HTMLElement | null>(null)

const props = withDefaults(defineProps<{
    paretoObjective1: string
    paretoObjective2: string
    onlyShowParetoFront: boolean
    objectiveCount: number
    active?: boolean
}>(), { active: true })

// the last reply with the configurations it was requested for: each point of the reply holds the index of its
// configuration among them. The switch redraws from this pair, as it only chooses which points are shown
let lastReply: any = null
let lastConfigurations: PointExp[] = []

async function render(canDraw: () => boolean) {
    const configurations = allRes.value
    const result = await MainClientApi.calculatePlot(
        "pareto_front",
        {
            "trials": configurations,
            "objective1": props.paretoObjective1,
            "objective2": props.paretoObjective2
        }
    )

    // the chart may have been unmounted, or stopped being shown, while the request was in flight
    if (!canDraw()) return
    lastReply = result
    lastConfigurations = configurations
    renderParetoFront(plotlyInstance.value!, paretofront.value!, result, configurations, props.onlyShowParetoFront, props.objectiveCount)
}

useChartRender({
    element: paretofront,
    plotly: plotlyInstance,
    sources: [
        allRes,
        () => props.paretoObjective1,
        () => props.paretoObjective2
    ],
    render,
    active: () => props.active,
    minIntervalMs: PLOT_REQUEST_INTERVAL_MS
})

// the switch is no source of the render, which would send a request: it redraws at once from the last reply, when
// there is one and the chart is shown
watch(() => props.onlyShowParetoFront, () => {
    if (!props.active || !lastReply || !plotlyInstance.value || !paretofront.value) return
    renderParetoFront(plotlyInstance.value, paretofront.value, lastReply, lastConfigurations, props.onlyShowParetoFront, props.objectiveCount)
})
</script>



<template>
  <div
    ref="paretofront"
  />
</template>