import type { ParameterSpec, SearchSpaceRegion } from '@/entities/experiment/model/experiment.model'

// the search space as main-node describes it: Algorithm activates either region A (alpha, flag, beta) or region B (gamma)
export const ALGORITHM = 'Context.SearchSpace.Algorithm'
export const ALPHA = 'Context.SearchSpace.Algorithm.A.alpha'
export const FLAG = 'Context.SearchSpace.Algorithm.A.flag'
export const BETA = 'Context.SearchSpace.Algorithm.A.beta'
export const GAMMA = 'Context.SearchSpace.Algorithm.B.gamma'

export const algorithm: ParameterSpec = {
    Name: ALGORITHM,
    Type: 'NominalHyperparameter',
    Level: 0,
    Categories: [`${ALGORITHM}.A`, `${ALGORITHM}.B`],
    Inactive: 'inactive'
}

export const alpha: ParameterSpec = { Name: ALPHA, Type: 'FloatHyperparameter', Level: 1, Lower: 0, Upper: 1, Inactive: -1 }

// a nominal parameter with a single category cannot span a plot axis
export const flag: ParameterSpec = {
    Name: FLAG,
    Type: 'NominalHyperparameter',
    Level: 1,
    Categories: [`${FLAG}.on`],
    Inactive: 'inactive'
}

export const beta: ParameterSpec = { Name: BETA, Type: 'IntegerHyperparameter', Level: 1, Lower: 1, Upper: 10, Inactive: -8 }

export const gamma: ParameterSpec = { Name: GAMMA, Type: 'IntegerHyperparameter', Level: 1, Lower: 1, Upper: 5, Inactive: -3 }

export const rootRegion: SearchSpaceRegion = { ActivationCategory: 'root', Parameters: [algorithm] }
export const regionA: SearchSpaceRegion = { ActivationCategory: ALGORITHM + '.A', Parameters: [alpha, flag, beta] }
export const regionB: SearchSpaceRegion = { ActivationCategory: ALGORITHM + '.B', Parameters: [gamma] }

export const regions: SearchSpaceRegion[] = [rootRegion, regionA, regionB]

// a region without the single-category parameter
export const regionAB: SearchSpaceRegion = {
    ActivationCategory: regionA.ActivationCategory,
    Parameters: regionA.Parameters.filter(parameter => parameter.Name !== FLAG)
}

// every parameter by its full name, as the store builds it from the regions
export const specsByName: Record<string, ParameterSpec> = Object.fromEntries(
    regions.flatMap(region => region.Parameters).map(parameter => [parameter.Name, parameter])
)

// a region of integer parameters with the given names, for specs that use short names
export const regionOf = (...names: string[]): SearchSpaceRegion => ({
    ActivationCategory: 'root',
    Parameters: names.map(Name => ({ Name, Type: 'IntegerHyperparameter', Level: 0, Lower: 1, Upper: 64, Inactive: -62 }))
})

// a categorical space for the heatmap: the nominal N0 activates the nominal N1 (under N01) or the ordinal O1 (under
// N02); in a flat space the three are one region
export const N0 = 'Context.SearchSpace.N0'
export const N1 = `${N0}.N01.N1`
export const O1 = `${N0}.N02.O1`

export const n0: ParameterSpec = {
    Name: N0, Type: 'NominalHyperparameter', Level: 0, Categories: [`${N0}.N01`, `${N0}.N02`], Inactive: 'inactive'
}
export const n1: ParameterSpec = {
    Name: N1, Type: 'NominalHyperparameter', Level: 0, Categories: [`${N1}.N11`, `${N1}.N12`], Inactive: 'inactive'
}
export const o1: ParameterSpec = {
    Name: O1, Type: 'OrdinalHyperparameter', Level: 0, Categories: [`${O1}.O11`, `${O1}.O12`], Inactive: 'inactive'
}

export const flatCategoricalRegion: SearchSpaceRegion = { ActivationCategory: 'root', Parameters: [n0, n1, o1] }

export const categoricalSpecsByName: Record<string, ParameterSpec> = { [N0]: n0, [N1]: n1, [O1]: o1 }
