<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Rank from './Rank.vue'
import RegionTitle from '../../../../entities/experiment/ui/RegionTitle.vue'
import { isAxisParameter } from '../../../../entities/experiment/lib/search-space'
import { cleanIdentifier } from '../../../../shared/lib'
import type { SearchSpaceRegion } from '../../../../entities/experiment/model/experiment.model'

defineOptions({ name: 'RankRegionPanel' })

const props = withDefaults(defineProps<{
    region: SearchSpaceRegion
    showTitle: boolean
    rankObjective: string
    active?: boolean
}>(), { active: true })

// parameters of the region that can span a rank axis
const rankParameterNames = computed(() =>
    props.region.Parameters.filter(isAxisParameter).map(parameter => parameter.Name)
)

const rankParam1 = ref("")
const rankParam2 = ref("")

// select the first two parameters of the region on initialization and new experiment description
watch(
    rankParameterNames,
    (params) => {
        rankParam1.value = params[0] ?? ""
        rankParam2.value = params[1] ?? ""
    },
    { immediate: true }
)
</script>

<template>
  <div>
    <RegionTitle
      v-if="showTitle"
      :region="region"
    />
    <div
      v-if="rankParameterNames.length < 2"
      class="text-body-2 text-medium-emphasis region-message"
    >
      Not enough parameters in this region for a rank plot.
    </div>
    <template v-else>
      <v-select
        v-model="rankParam1"
        :items="rankParameterNames"
        :item-title="cleanIdentifier"
        :item-value="(parameter: string) => parameter"
        label="Parameter 1"
        density="compact"
        variant="outlined"
        hide-details
        class="user-input"
      />
      <v-select
        v-model="rankParam2"
        :items="rankParameterNames"
        :item-title="cleanIdentifier"
        :item-value="(parameter: string) => parameter"
        label="Parameter 2"
        density="compact"
        variant="outlined"
        hide-details
        class="user-input"
      />
      <Rank
        :active="active"
        :region="region"
        :rank-param1="rankParam1"
        :rank-param2="rankParam2"
        :rank-objective="rankObjective"
      />
    </template>
  </div>
</template>

<style scoped>
.user-input {
  margin: 10px
}
.region-message {
  margin: 10px
}
</style>
