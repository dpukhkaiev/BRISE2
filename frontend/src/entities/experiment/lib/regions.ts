import { SEARCH_SPACE_PREFIX } from './search-space'
import type { SearchSpaceRegion } from '../model/experiment.model'

// the top-level region is activated by 'root'; any other region by the category that activates its parameters
export function regionLabel(region: SearchSpaceRegion): string {
    if (!region.ActivationCategory.startsWith(`${SEARCH_SPACE_PREFIX}.`)) {
        return 'Top-level parameters'
    }
    return region.ActivationCategory.slice(SEARCH_SPACE_PREFIX.length + 1)
}

// keeps only the configurations in which every given parameter was active
export function configurationsWithParameters<T extends { parameters: Record<string, unknown> }>(
    configurations: T[],
    parameters: string[]
): T[] {
    return configurations.filter(configuration =>
        parameters.every(parameter => configuration.parameters[parameter] !== undefined)
    )
}

// keeps the configurations that belong to the region: those in which at least one of its parameters is active. The
// parameters of a region of a hierarchical space are active together, so the configurations of other regions have none of
// them; in a flat space every configuration has the parameters that are always active.
export function configurationsOfRegion<T extends { parameters: Record<string, unknown> }>(
    configurations: T[],
    region: SearchSpaceRegion
): T[] {
    return configurations.filter(configuration =>
        region.Parameters.some(parameter => configuration.parameters[parameter.Name] !== undefined)
    )
}
